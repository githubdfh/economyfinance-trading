"""用 qwen4-max 给 Rubric 评测集做离线标注（只用于评估，不参与线上定级）。

- 输入：build_eval.py 生成的 rubric_eval_1215.json
- 输出：labels_pass1.json（uid -> level / confidence / reason）
- 系统提示词内嵌 docs/importance-rubric.md 全文；不给模型看自动等级或规则。
- 支持断点续跑：已出现在输出里的 uid 会跳过；每个 batch 完成后落盘。
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import sys
import threading
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from utils.llm_client import LLMClient, resolve_api_key_with_source  # noqa: E402

TMP_FILE = ROOT / "analysis" / "rubric_eval" / "_label_checkpoint.json.tmp"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def build_system_prompt() -> str:
    rubric = (ROOT / "docs" / "importance-rubric.md").read_text(encoding="utf-8")
    preamble = """你是财经新闻重要性分级的离线标注员。下面给出完整的《重要性分级 Rubric》。请只按这份 Rubric 判断，不参考任何自动评分或预测，也不要自行增加新规则。

标注步骤：
1. 先读标题和正文（正文最多前 500 字，和规则实现使用同一窗口）。
2. 找是否有新增、可验证的事实；纯汇总/回顾、预测/假设、纯行情、外国普通表态、没有新升级的持续冲突通常是 1。
3. 按 5 > 4 > 3 > 2 > 1 取最高类型，并逐条应用 Rubric 的裁决与边界。
4. 特别小心以下边界（全部来自下面 Rubric）：
   - “国家政策”必须是中国国家级主体/部委发布的全国性政策、制度、规则、配额、反倾销等；国家级部委的全国性行业政策也算 5。
   - 纯工作会/工作部署（没有政策发布）→ 2；央行逆回购、MLF 等日常操作 → 2；降准、降息、政策利率调整 → 5。
   - 地方行业政策 → 4；行业协会发布的行业规则/准入 → 4；行业级供需/价格变化 → 4。
   - 单个公司公告/项目/扩产/回购/业绩/监管处罚 → 3；只有明确改变全行业供需/价格/格局的龙头事件 → 4。单个公司的监管处罚不因出现“证监会”三个字而变成 5。
   - 外国普通消息 → 1；外国公司真实公告/重大事件 → 3；外国央行重大决议/战争制裁/直接影响全球定价 → 4；大型主权基金/养老金的资产配置变化 → 4；局部海域/油轮/小型事故且无主权重大表态 → 2；持续冲突没有新升级 → 1。
   - 汇总里首次披露国家政策 → 5、行业政策 → 4、公司公告 → 3；否则纯汇总 → 1。汇总/外国行情若同时含公司/监管/财报等事件，至少按 2 星事件处理。
   - 股票市场单纯涨跌幅/开盘收盘行情（没有公告、政策、合同、业绩、投资、回购、IPO、监管函、披露等新增事件）→ 1；标题含“异动”+涨跌幅，且只含业绩/指引/营收/EPS/盈利、没有严重事件 → 1。海外产品价格/行业价格指数不按此降级。
   - 券商/分析师/媒体的预测、展望、假设 → 1；官方政策文件/正式决议 → 按 5/4。
   - VIP/付费/不可读内容按过滤处理，不评分；但给你判断的文本是正常可读的。
5. 拿不准时，按 Rubric 的字面边界和“是否有新增可验证事实”优先，选最符合原文的等级，不要凭新闻影响力猜。

===== Rubric 全文开始 =====
"""
    footer = """
===== Rubric 全文结束 =====

输出要求（必须严格遵守）：
只输出一个严格 JSON 对象，不要 Markdown 代码围栏或额外解释：
{"results":[{"i":1,"level":3,"confidence":"high","reason":"..."}]}
- i 是输入数组里的 i（从 1 开始），每条都要且只能出现一次。
- level 是 1–5 的整数。
- confidence 只能是 high/medium/low。
- reason 不超过 40 个汉字，说明命中的 Rubric 依据。
"""
    return preamble + rubric + footer


SYSTEM_PROMPT = build_system_prompt()
PROMPT_SHA = _sha(SYSTEM_PROMPT + "\n--user--\n" + "json title/content")


def _extract_levels(raw: str, batch: list[dict]) -> dict[str, dict]:
    data = LLMClient._extract_json(raw)
    if isinstance(data, dict):
        entries = data.get("results") or data.get("labels") or data.get("items") or []
    elif isinstance(data, list):
        entries = data
    else:
        entries = []
    out: dict[str, dict] = {}
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        try:
            idx = int(entry.get("i", entry.get("id", entry.get("index"))))
        except (TypeError, ValueError):
            continue
        if idx < 1 or idx > len(batch):
            continue
        level = entry.get("level", entry.get("label", entry.get("importance")))
        try:
            level = int(level)
        except (TypeError, ValueError):
            continue
        if level not in (1, 2, 3, 4, 5):
            continue
        confidence = str(entry.get("confidence") or "medium").strip().lower()
        if confidence not in ("high", "medium", "low"):
            confidence = "medium"
        reason = str(entry.get("reason") or "").strip().replace("\n", " ")[:300]
        out[batch[idx - 1]["uid"]] = {
            "level": level,
            "confidence": confidence,
            "reason": reason,
        }
    return out


def _call(
    batch: list[dict],
    llm_cfg: dict,
    api_key: str,
    temperature: float,
    max_tokens: int,
) -> tuple[dict[str, dict], dict, str]:
    client = LLMClient(
        api_key=api_key,
        base_url=llm_cfg.get("base_url", ""),
        model=llm_cfg.get("model", "qwen4-max"),
        provider=llm_cfg.get("provider", "openai"),
        max_tokens=max_tokens,
        temperature=temperature,
        extra_body=llm_cfg.get("extra_body") or None,
        pricing=llm_cfg.get("pricing") or None,
    )
    payload = [
        {"i": i, "title": item["title"], "content": item["content"]}
        for i, item in enumerate(batch, 1)
    ]
    raw = client.chat(json.dumps(payload, ensure_ascii=False), system=SYSTEM_PROMPT)
    usage = client.usage_summary()
    return _extract_levels(raw, batch), usage, raw


def label_batch(
    batch: list[dict],
    llm_cfg: dict,
    api_key: str,
    temperature: float,
    max_tokens: int,
    retries: int = 3,
) -> tuple[dict[str, dict], dict]:
    """标注一个 batch；缺项/解析失败时缩小到缺项重试，最多 3 轮。"""
    got: dict[str, dict] = {}
    total_usage = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "estimated_cost": 0.0}
    remaining = list(batch)
    raw = ""
    for attempt in range(retries + 1):
        if not remaining:
            break
        try:
            one, usage, raw = _call(remaining, llm_cfg, api_key, temperature, max_tokens)
        except Exception as exc:  # noqa: BLE001 - 网络/鉴权等错误统一重试
            print(f"  [retry {attempt + 1}] {type(exc).__name__}: {str(exc)[:200]}", flush=True)
            time.sleep(min(2 ** attempt * 2, 12))
            continue
        got.update(one)
        for key in total_usage:
            total_usage[key] += usage.get(key, 0) or 0
        pending = [x for x in batch if x["uid"] not in got]
        if not pending:
            break
        if attempt == retries:
            print(f"  [missing] {len(pending)} 条仍缺失: {[x['uid'] for x in pending][:5]}", flush=True)
            print(f"  [raw tail] {raw[-300:]!r}", flush=True)
        remaining = pending
        time.sleep(1)
    return got, total_usage


def _atomic_write(path: Path, doc: dict) -> None:
    TMP_FILE.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    TMP_FILE.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--eval", default=str(ROOT / "analysis" / "rubric_eval" / "rubric_eval_1215.json")
    )
    parser.add_argument(
        "--out", default=str(ROOT / "analysis" / "rubric_eval" / "labels_pass1.json")
    )
    parser.add_argument("--batch-size", type=int, default=5)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--max-tokens", type=int, default=4000)
    parser.add_argument("--limit", type=int, default=0, help="只标前 N 条（试跑用）")
    parser.add_argument("--pass-name", default="pass1")
    args = parser.parse_args()

    eval_path = Path(args.eval).resolve()
    out_path = Path(args.out).resolve()
    eval_doc = json.loads(eval_path.read_text(encoding="utf-8"))
    items = eval_doc["items"]
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    llm_cfg = cfg["llm"]
    api_key, key_source = resolve_api_key_with_source(llm_cfg)
    if not api_key:
        raise SystemExit("没有找到 LLM API Key")

    out_doc = {"meta": {}, "labels": {}}
    if out_path.exists():
        out_doc = json.loads(out_path.read_text(encoding="utf-8"))
    labels = out_doc.setdefault("labels", {})
    meta = out_doc.setdefault("meta", {})
    meta.update({
        "pass": args.pass_name,
        "model": llm_cfg.get("model"),
        "base_url": llm_cfg.get("base_url"),
        "temperature": args.temperature,
        "prompt_sha": PROMPT_SHA,
        "eval_file": str(eval_path.relative_to(ROOT)).replace("\\", "/"),
        "key_source": key_source,
    })

    pending = [x for x in items if x["uid"] not in labels]
    if args.limit:
        pending = pending[: args.limit]
    print(
        f"total {len(items)}, already labeled {len(labels)}, pending {len(pending)}, "
        f"batch {args.batch_size}, workers {args.workers}",
        flush=True,
    )
    if not pending:
        print("nothing to do")
        return

    batches = [pending[i : i + args.batch_size] for i in range(0, len(pending), args.batch_size)]
    lock = threading.Lock()
    done = 0
    used = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0}

    def worker(batch: list[dict]) -> tuple[dict[str, dict], dict]:
        return label_batch(
            batch, llm_cfg, api_key, args.temperature, args.max_tokens
        )

    started = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(worker, batch): batch for batch in batches}
        for fut in concurrent.futures.as_completed(futures):
            got, usage = fut.result()
            with lock:
                labels.update(got)
                done += 1
                for key in used:
                    used[key] += usage.get(key, 0) or 0
                meta["usage"] = used
                meta["labeled"] = len(labels)
                meta["elapsed_sec"] = round(time.time() - started, 1)
                for item in items:
                    labels.get(item["uid"], {})["tag"] = args.pass_name
                _atomic_write(out_path, out_doc)
            print(
                f"  batch {done}/{len(batches)} -> {len(labels)}/{len(items)} "
                f"({usage.get('calls', 0)} calls, {usage.get('prompt_tokens', 0)} in / "
                f"{usage.get('completion_tokens', 0)} out)",
                flush=True,
            )

    meta["usage"] = used
    meta["labeled"] = len(labels)
    meta["elapsed_sec"] = round(time.time() - started, 1)
    missing = [x["uid"] for x in items if x["uid"] not in labels]
    meta["missing_uid"] = missing
    price_in = float(llm_cfg.get("pricing", {}).get("input_price_per_m", 0) or 0)
    price_out = float(llm_cfg.get("pricing", {}).get("output_price_per_m", 0) or 0)
    meta["estimated_cost"] = round(
        used["prompt_tokens"] / 1_000_000 * price_in
        + used["completion_tokens"] / 1_000_000 * price_out,
        4,
    )
    _atomic_write(out_path, out_doc)
    print(
        f"done labeled={len(labels)} missing={len(missing)} "
        f"in={used['prompt_tokens']} out={used['completion_tokens']} "
        f"cost~={meta['estimated_cost']} elapsed={meta['elapsed_sec']}s",
        flush=True,
    )


if __name__ == "__main__":
    main()
