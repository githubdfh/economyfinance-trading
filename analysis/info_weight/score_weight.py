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
from utils.information_weight import (  # noqa: E402
    PROMPT_SHA, SYSTEM_PROMPT, compute_weight, extract_records,
)

TMP_FILE = ROOT / "analysis" / "info_weight" / "_score_checkpoint.json.tmp"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _call(batch, llm_cfg, api_key, temperature, max_tokens, system_prompt=SYSTEM_PROMPT):
    client = LLMClient(
        api_key=api_key, base_url=llm_cfg.get("base_url", ""),
        model=llm_cfg.get("model", "qwen4-max"), provider=llm_cfg.get("provider", "openai"),
        max_tokens=max_tokens, temperature=temperature,
        extra_body=llm_cfg.get("extra_body") or None, pricing=llm_cfg.get("pricing") or None,
        max_retries=0, timeout=90,
    )
    payload = [{"i": i, "title": x["title"], "content": x["content"]}
               for i, x in enumerate(batch, 1)]
    raw = client.chat(json.dumps(payload, ensure_ascii=False), system=system_prompt)
    return extract_records(raw, [x["uid"] for x in batch]), client.usage_summary(), raw


def score_batch(batch, llm_cfg, api_key, temperature, max_tokens, retries=3,
                system_prompt=SYSTEM_PROMPT):
    got, usage, raw = {}, {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0,
                           "estimated_cost": 0.0}, ""
    remaining = list(batch)
    for attempt in range(retries + 1):
        if not remaining:
            break
        try:
            one, u, raw = _call(remaining, llm_cfg, api_key, temperature, max_tokens,
                                system_prompt=system_prompt)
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
    ap.add_argument("--addendum", default="", help="可选：追加到 prompt 的 v0.3 锚点补充文件")
    ap.add_argument("--rubric-version", default="v0.2")
    args = ap.parse_args()

    inp = Path(args.inp).resolve(); outp = Path(args.out).resolve()
    eval_doc = json.loads(inp.read_text(encoding="utf-8")); items = eval_doc["items"]
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))["llm"]
    api_key, key_source = resolve_api_key_with_source(cfg)
    if not api_key:
        raise SystemExit("no API key")

    system_prompt = SYSTEM_PROMPT
    prompt_sha = PROMPT_SHA
    addendum_path = ""
    if args.addendum:
        addendum_path = Path(args.addendum).resolve()
        addendum = addendum_path.read_text(encoding="utf-8")
        system_prompt = SYSTEM_PROMPT + "\n\n" + addendum
        prompt_sha = _sha(system_prompt + "\n--user--\n" + "json title/content")

    doc = {"meta": {}, "scores": {}}
    if outp.exists():
        doc = json.loads(outp.read_text(encoding="utf-8"))
    scores = doc.setdefault("scores", {}); meta = doc.setdefault("meta", {})
    meta.update({"pass": args.pass_name, "model": cfg.get("model"),
                 "temperature": args.temperature, "prompt_sha": prompt_sha,
                 "rubric_version": args.rubric_version,
                 "addendum_file": str(addendum_path.relative_to(ROOT)).replace("\\", "/") if addendum_path else "",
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
        return score_batch(b, cfg, api_key, args.temperature, args.max_tokens,
                           system_prompt=system_prompt)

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
