"""构建独立的 Rubric 评测集（仅做离线评估）。

流程：
1. 从 data/news.db 取 2026-12 的资讯；
2. 排除人工复验/测试集里已出现过的 URL，避免复用调参样本；
3. 用当前 rubric_v1 的预测等级做分层，固定 seed 抽 300 条；
4. 每层按固定 seed 再切出约 1/3 作为 holdout（调规则时只看 dev）。

输出 json 不含 LLM 标签；标签由 label_eval.py 单独写入。
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import random
import sqlite3
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from utils.rubric_v1 import RUBRIC_VERSION, classify  # noqa: E402

CST = dt.timezone(dt.timedelta(hours=8))
DEFAULT_ALLOCATION = {1: 80, 2: 70, 3: 70, 4: 45, 5: 35}
SEED = 20261215
START = dt.datetime(2026, 12, 1, tzinfo=CST)


def _load_existing_urls() -> set[str]:
    """已有 40 条人工标注（20 测试集 + 20 定稿版）的 URL，全部排除。"""
    urls: set[str] = set()
    for path in sorted((ROOT / "annotation").glob("*.xlsx")):
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        rows = ws.iter_rows(values_only=True)
        header = [str(v or "").strip() for v in next(rows)]
        if "原文链接" not in header:
            continue
        idx = header.index("原文链接")
        for row in rows:
            if idx < len(row) and row[idx]:
                urls.add(str(row[idx]).strip())
        wb.close()
    return urls


def _load_candidates(excluded_urls: set[str]) -> tuple[list[dict], int]:
    db_path = ROOT / "data" / "news.db"
    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        "SELECT id, source, source_id, title, content, publish_time, url "
        "FROM news WHERE publish_time >= ? ORDER BY id",
        (START.timestamp(),),
    ).fetchall()
    conn.close()

    candidates: list[dict] = []
    seen_urls: set[str] = set()
    skipped_excluded = 0
    for db_id, source, source_id, title, content, publish_time, url in rows:
        title = (title or "").strip()
        content = (content or "").strip()
        url = (url or "").strip()
        if not title or not content:
            continue
        if url and url in excluded_urls:
            skipped_excluded += 1
            continue
        if url and url in seen_urls:
            continue
        if url:
            seen_urls.add(url)
        result = classify(title, content)
        candidates.append({
            "db_id": db_id,
            "source": source or "",
            "source_id": str(source_id or ""),
            "url": url,
            "publish_date": dt.datetime.fromtimestamp(publish_time, CST).strftime("%Y-%m-%d"),
            "title": title,
            "content": content[:500],
            "content_chars_full": len(content),
            "predicted_level": result.level,
            "predicted_rule": result.rule,
            "predicted_confidence": result.confidence,
            "strata_level": result.level,
        })
    return candidates, skipped_excluded


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--out", default=str(ROOT / "analysis" / "rubric_eval" / "rubric_eval_1215.json")
    )
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument(
        "--exclude-eval", action="append", default=[],
        help="已有 rubric 评测集 json（按 db_id 排除，可重复）",
    )
    args = parser.parse_args()

    excluded_urls = _load_existing_urls()
    candidates, skipped_excluded = _load_candidates(excluded_urls)
    excluded_db_ids: set[int] = set()
    for path in args.exclude_eval:
        prev = json.loads(Path(path).read_text(encoding="utf-8"))
        excluded_db_ids.update(int(x["db_id"]) for x in prev.get("items", []))
    if excluded_db_ids:
        before = len(candidates)
        candidates = [x for x in candidates if int(x["db_id"]) not in excluded_db_ids]
        skipped_excluded += before - len(candidates)
    strata: dict[int, list[dict]] = collections.defaultdict(list)
    for item in candidates:
        strata[item["strata_level"]].append(item)

    rng = random.Random(args.seed)
    sampled: dict[int, list[dict]] = {}
    for level in sorted(strata):
        pool = list(strata[level])
        rng.shuffle(pool)
        k = DEFAULT_ALLOCATION[level]
        if k > len(pool):
            raise SystemExit(f"level {level} 只有 {len(pool)} 条，不够抽 {k} 条")
        sampled[level] = pool[:k]

    split_counts: dict[int, dict[str, int]] = {}
    for level, pool in sampled.items():
        rng.shuffle(pool)
        n_holdout = round(len(pool) / 3)
        holdout_ids = {id(x) for x in pool[:n_holdout]}
        for item in pool:
            item["split"] = "holdout" if id(item) in holdout_ids else "dev"
        split_counts[level] = {
            "dev": len(pool) - n_holdout,
            "holdout": n_holdout,
        }

    items: list[dict] = []
    for level in sorted(sampled):
        for item in sorted(sampled[level], key=lambda x: x["db_id"]):
            items.append(item)
    items.sort(key=lambda x: (x["split"] != "dev", x["strata_level"], x["db_id"]))
    for i, item in enumerate(items, 1):
        item["uid"] = f"R{i:03d}"
        n_level = len(strata[item["strata_level"]])
        item["stratum_population"] = n_level
        item["sampling_weight_full"] = round(
            n_level / sum(1 for x in items if x["strata_level"] == item["strata_level"]), 4
        )
    # sampling_weight_full 是「全评测集」的分层权重；dev/holdout 的加权指标
    # 由 evaluate.py 用各自层内样本数重新计算（N_h / n_h_split）。

    meta = {
        "created": "2026-12-15",
        "seed": args.seed,
        "rubric_version_at_sampling": RUBRIC_VERSION,
        "db": "data/news.db",
        "universe": {
            "publish_from": START.isoformat(),
            "rows_scanned": len(candidates) + skipped_excluded,
            "excluded_existing_annotation_urls_skipped": skipped_excluded,
            "excluded_urls": len(excluded_urls),
            "candidate_count": len(candidates),
            "level_counts": {str(k): len(v) for k, v in sorted(strata.items())},
            "excluded_previous_eval_db_ids": len(excluded_db_ids),
        },
        "allocation": {str(k): v for k, v in DEFAULT_ALLOCATION.items()},
        "sample_count": len(items),
        "split_counts_by_level": {str(k): v for k, v in split_counts.items()},
        "notes": [
            "分层变量是 rubric_v1 的预测等级；后续改规则后仍用同一分层做分布加权。",
            "content 为正文前 500 字，与 rubric_v1.classify 使用的窗口一致。",
            "已有 40 条人工标注的 URL 已排除，避免在调参样本上评估。",
        ],
    }
    out = {"meta": meta, "items": items}
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {args.out}: {len(items)} items")
    print("universe", meta["universe"]["candidate_count"], meta["universe"]["level_counts"])
    print("split", split_counts)


if __name__ == "__main__":
    main()
