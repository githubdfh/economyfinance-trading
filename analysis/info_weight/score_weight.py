"""离线给信息权重体系 v0.1 打样（qwen4-max）。

输入：`docs/information-weight-system.md` 全文 + 一批 title/content。
每条让模型给出 P/M/I/F/D/E/K、has_new_fact、micro_anchor、red_flag、why。
W 由本脚本按文档公式计算，不信任模型自己报的分数。

用法：
    python analysis/info_weight/score_weight.py --in ... --out ... --limit 5
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import sys
import threading
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from utils.llm_client import LLMClient, resolve_api_key_with_source  # noqa: E402

TMP_FILE = ROOT / "analysis" / "info_weight" / "_score_checkpoint.json.tmp"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def build_system_prompt() -> str:
    doc = (ROOT / "docs" / "information-weight-system.md").read_text(encoding="utf-8")
    preamble = """你是离线信息权重打样员。下面给出《信息权重体系 v0.2》全文。请严格按该体系给每条资讯打分，不参考别的评分，也不要自行增加规则。

必须先做闸门，再打分：
1. has_new_fact：本条资讯的新闻点有没有新增、可验证的事实？没有填 false（后续 W=0）。
   正文里“消息面上”引自昨日/此前公告、旧数据、旧新闻的，只是背景，不算本条新事实；
   官员回应/评论别人已发布的政策，也只是表态。只有行情+旧闻 → false。
2. micro_anchor：能否指出至少一个受影响的价格/量/成本/资本/规则变量？不能填 false（后续）
3. red_flag：杠杆/流动性危机、造假/审计异常、实控人诚信、退市/永久损失、不可逆制裁/国有化等，true 表示先调查不排序；否则 false。
4. 按文档的 0-4 锚点给 P M I F D E K：
   - P 政治经济结构（30%）：规则/权利/利益/分配变化，不是“有政策”三个字；
   - M 宏观机器（15%）：经过哪个宏观变量/政策反应函数，不是宏观预测；
   - I 行业利润池（20%）：供需/价格/成本/准入/议价权/集中度；
   - F 企业微观基础（25%）：收入、销量、毛利、成本、CAPEX、ROIC、现金流、资本配置、治理；
   - D 耐久（10%）：0 一次性 / 1 <1年 / 2 1–3年 / 3 >3年 / 4 永久；
   - E 证据（0-4）：0 传闻 / 1 单一媒体 / 2 公告或行业数据 / 3 正式文件、审计、原始数据 / 4 多源独立验证；
   - K 能力圈（0-4）：0 解释不了 / 1 只懂概念 / 2 懂行业和会计 / 3 能写清单位经济和风险 / 4 长期跟踪。
5. why 用不超过 60 个汉字，说明“事实 + 传导 + 为什么这些分”。不要写投资建议。
6. 文档里的 R068 等示例只是说明分法；不要复用它们的分数。某条信息如果不在能力圈内，K 低即可，不要自行把 F 等改高。

只输出严格 JSON 对象，不要 Markdown 围栏：
{"results":[{"i":1,"has_new_fact":true,"micro_anchor":true,"red_flag":false,"P":2,"M":3,"I":2,"F":1,"D":2,"E":3,"K":3,"why":"..."}]}
- i 从 1 开始且每条出现一次；
- P/M/I/F/D/E/K 必须是 0-4 的整数；
- 布尔值只能是 true/false。

===== 信息权重体系 v0.1 全文开始 =====
"""
    footer = "\n===== 信息权重体系 v0.1 全文结束 ====="
    return preamble + doc + footer


SYSTEM_PROMPT = build_system_prompt()
PROMPT_SHA = _sha(SYSTEM_PROMPT + "\n--user--\n" + "json title/content")


def _int4(v):
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if 0 <= n <= 4 else None


def _bool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("true", "1", "yes", "是"):
            return True
        if s in ("false", "0", "no", "否"):
            return False
    return None


def _extract(raw: str, batch: list[dict]) -> dict[str, dict]:
    data = LLMClient._extract_json(raw)
    entries = data.get("results") if isinstance(data, dict) else data
    out: dict[str, dict] = {}
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        try:
            i = int(e.get("i"))
        except (TypeError, ValueError):
            continue
        if i < 1 or i > len(batch):
            continue
        fields = {}
        for key in "pmifdek":
            n = _int4(e.get(key.upper()))
            if n is None:
                fields = None
                break
            fields[key] = n
        if fields is None:
            continue
        hf = _bool(e.get("has_new_fact"))
        ma = _bool(e.get("micro_anchor"))
        rf = _bool(e.get("red_flag"))
        if hf is None or ma is None or rf is None:
            continue
        fields.update({"has_new_fact": hf, "micro_anchor": ma,
                       "red_flag": rf,
                       "why": str(e.get("why") or "").replace("\n", " ")[:300]})
        out[batch[i - 1]["uid"]] = fields
    return out


def compute_weight(rec: dict) -> dict:
    """按 docs/information-weight-system.md §4-6 算 W 与带。"""
    if not rec["has_new_fact"]:
        return {"base": 0.0, "raw_w": 0.0, "band": "W0"}
    base = 100 * (0.30 * rec["p"] + 0.15 * rec["m"] + 0.20 * rec["i"]
                  + 0.25 * rec["f"] + 0.10 * rec["d"]) / 4
    # v0.2: E 是闸门/置信，K 是个人变量，均不再乘进通用 W。
    w = base

    def band(v):
        if v >= 75:
            return "W4"
        if v >= 55:
            return "W3"
        if v >= 35:
            return "W2"
        if v >= 15:
            return "W1"
        return "W0"

    b = band(w)
    cap = b
    if rec["e"] <= 1 or rec["d"] <= 1:
        cap = min(cap, "W1", key=lambda s: int(s[1]))
    if not rec["micro_anchor"]:
        cap = min(cap, "W2", key=lambda s: int(s[1]))
    if rec["red_flag"]:
        cap = "RED"
    return {"base": round(base, 1), "raw_w": round(w, 1), "band": cap,
            "personal_fit_k": rec["k"]}


def _call(batch, llm_cfg, api_key, temperature, max_tokens):
    client = LLMClient(
        api_key=api_key, base_url=llm_cfg.get("base_url", ""),
        model=llm_cfg.get("model", "qwen4-max"), provider=llm_cfg.get("provider", "openai"),
        max_tokens=max_tokens, temperature=temperature,
        extra_body=llm_cfg.get("extra_body") or None, pricing=llm_cfg.get("pricing") or None,
    )
    payload = [{"i": i, "title": x["title"], "content": x["content"]}
               for i, x in enumerate(batch, 1)]
    raw = client.chat(json.dumps(payload, ensure_ascii=False), system=SYSTEM_PROMPT)
    return _extract(raw, batch), client.usage_summary(), raw


def score_batch(batch, llm_cfg, api_key, temperature, max_tokens, retries=3):
    got, usage, raw = {}, {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0,
                           "estimated_cost": 0.0}, ""
    remaining = list(batch)
    for attempt in range(retries + 1):
        if not remaining:
            break
        try:
            one, u, raw = _call(remaining, llm_cfg, api_key, temperature, max_tokens)
        except Exception as exc:  # noqa: BLE001
            print(f"  [retry {attempt+1}] {type(exc).__name__}: {str(exc)[:160]}", flush=True)
            time.sleep(min(2 ** attempt * 2, 12))
            continue
        got.update(one)
        for k in usage:
            usage[k] += u.get(k, 0) or 0
        remaining = [x for x in batch if x["uid"] not in got]
        if not remaining:
            break
        print(f"  [missing] {len(remaining)}: {[x['uid'] for x in remaining][:5]} raw_tail={raw[-200:]!r}", flush=True)
        time.sleep(1)
    return got, usage


def _atomic_write(path: Path, doc: dict) -> None:
    TMP_FILE.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    TMP_FILE.replace(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default=str(ROOT / "analysis" / "info_weight" / "weight_pilot_60.json"))
    ap.add_argument("--out", default=str(ROOT / "analysis" / "info_weight" / "scores_pilot_v01.json"))
    ap.add_argument("--batch-size", type=int, default=5)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--max-tokens", type=int, default=4000)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pass-name", default="weight_v01_pass1")
    args = ap.parse_args()

    inp = Path(args.inp).resolve(); outp = Path(args.out).resolve()
    eval_doc = json.loads(inp.read_text(encoding="utf-8")); items = eval_doc["items"]
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))["llm"]
    api_key, key_source = resolve_api_key_with_source(cfg)
    if not api_key:
        raise SystemExit("no API key")

    doc = {"meta": {}, "scores": {}}
    if outp.exists():
        doc = json.loads(outp.read_text(encoding="utf-8"))
    scores = doc.setdefault("scores", {}); meta = doc.setdefault("meta", {})
    meta.update({"pass": args.pass_name, "model": cfg.get("model"),
                 "temperature": args.temperature, "prompt_sha": PROMPT_SHA,
                 "input_file": str(inp.relative_to(ROOT)).replace("\\", "/"),
                 "key_source": key_source})

    pending = [x for x in items if x["uid"] not in scores]
    if args.limit:
        pending = pending[: args.limit]
    print(f"total {len(items)} pending {len(pending)}", flush=True)
    if not pending:
        return

    batches = [pending[i:i + args.batch_size] for i in range(0, len(pending), args.batch_size)]
    lock = threading.Lock(); done = 0; used = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0}
    start = time.time()

    def worker(b):
        return score_batch(b, cfg, api_key, args.temperature, args.max_tokens)

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(worker, b): b for b in batches}
        for fut in concurrent.futures.as_completed(futs):
            got, usage = fut.result()
            with lock:
                scores.update(got); done += 1
                for k in used:
                    used[k] += usage.get(k, 0) or 0
                meta["usage"] = used; meta["scored"] = len(scores)
                meta["elapsed_sec"] = round(time.time() - start, 1)
                _atomic_write(outp, doc)
            print(f"  batch {done}/{len(batches)} -> {len(scores)}/{len(items)}", flush=True)

    for uid, rec in list(scores.items()):
        rec["weight"] = compute_weight(rec)
    meta["usage"] = used; meta["scored"] = len(scores)
    meta["elapsed_sec"] = round(time.time() - start, 1)
    meta["missing_uid"] = [x["uid"] for x in items if x["uid"] not in scores]
    pin = float(cfg.get("pricing", {}).get("input_price_per_m", 0) or 0)
    pout = float(cfg.get("pricing", {}).get("output_price_per_m", 0) or 0)
    meta["estimated_cost"] = round(used["prompt_tokens"] / 1e6 * pin
                                   + used["completion_tokens"] / 1e6 * pout, 4)
    _atomic_write(outp, doc)
    print(f"done scored={len(scores)} missing={len(meta['missing_uid'])} cost~={meta['estimated_cost']}")


if __name__ == "__main__":
    main()
