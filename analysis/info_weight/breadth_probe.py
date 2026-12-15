"""探索：让 qwen4-max 单独给40条人工样本打 影响广度B / 决策层级L（0-4），
检验这两把用户明确的尺是否能解释人工 W 标签。不参与当前 shadow。
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "analysis" / "info_weight"
import sys
sys.path.insert(0, str(ROOT))
from utils.llm_client import LLMClient, resolve_api_key_with_source  # noqa: E402

SYSTEM = """你是信息权重体系的双维评分员。只输出 B（影响广度）和 L（决策层级），不要给 W，不要评分维度。
B 影响广度 0-4：
0=无外溢；1=单一公司/项目/少数人；2=一个行业或地区/单一职业群体/有限机构；
3=多个行业/全国性市场/大量投资者；4=全民、全国长期资金（社保/养老/公共财政）或全国基础制度。
L 决策层级 0-4：
0=无政策含义；1=一般表态、行业自律、基层执行；2=部门调控/操作规则/地方政策；
3=全国性跨部门规则/重要改革；4=中央决策层（政治局、中央经济工作会议等）的跨周期指导方向或国家基础制度。
判断的是这条资讯实质影响谁、由谁定调；不是传播量。只输出JSON：
{"results":[{"i":1,"B":3,"L":4,"why":"不超过30字"}]}"""


def call_batch(batch, cfg, api_key):
    client = LLMClient(api_key=api_key, base_url=cfg.get("base_url", ""), model=cfg.get("model", "qwen4-max"),
                       provider=cfg.get("provider", "openai"), max_tokens=2000, temperature=0.0,
                       extra_body=cfg.get("extra_body") or None, pricing=cfg.get("pricing") or None)
    payload = [{"i": i, "title": x["title"], "content": (x.get("content") or "")[:500]}
               for i, x in enumerate(batch, 1)]
    raw = client.chat(json.dumps(payload, ensure_ascii=False), system=SYSTEM)
    data = LLMClient._extract_json(raw)
    entries = data.get("results") if isinstance(data, dict) else data
    out = {}
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        i = int(e.get("i", 0))
        if 1 <= i <= len(batch):
            out[batch[i - 1]["uid"]] = {"B": e.get("B"), "L": e.get("L"), "why": e.get("why", "")}
    return out, client.usage_summary()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(BASE / "breadth_level_40.json"))
    ap.add_argument("--batch-size", type=int, default=5)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    items = json.loads((BASE / "human_input_40.json").read_text(encoding="utf-8"))["items"]
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))["llm"]
    api_key, _ = resolve_api_key_with_source(cfg)
    if not api_key:
        raise SystemExit("no key")
    batches = [items[i:i + args.batch_size] for i in range(0, len(items), args.batch_size)]
    scores, used = {}, {"prompt_tokens": 0, "completion_tokens": 0, "calls": 0}
    start = time.time()

    def work(b):
        return call_batch(b, cfg, api_key)

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for mapping, u in ex.map(work, batches):
            scores.update(mapping)
            for k in used:
                used[k] += u.get(k, 0) or 0
    meta = {"n": len(items), "scored": len(scores), "model": cfg.get("model"),
            "usage": used, "elapsed_sec": round(time.time() - start, 1),
            "pricing": cfg.get("pricing")}
    pin = float(cfg.get("pricing", {}).get("input_price_per_m", 0) or 0)
    pout = float(cfg.get("pricing", {}).get("output_price_per_m", 0) or 0)
    meta["estimated_cost"] = round(used["prompt_tokens"] / 1e6 * pin + used["completion_tokens"] / 1e6 * pout, 4)
    Path(args.out).write_text(json.dumps({"meta": meta, "scores": scores}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("scored", len(scores), "cost", meta["estimated_cost"])


if __name__ == "__main__":
    main()
