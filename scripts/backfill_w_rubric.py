"""分批回填 LEGACY 行的 W rubric（可断点续跑）。

- 只选 `importance_band='LEGACY'` 的行，按 `--order` 顺序每 `--chunk-size` 条一组；
- 每组用 InformationWeightShadow + 当前冻结 prompt 评 W，映射 W0→1…W4→5 / RED→0；
- 每成功一组：先原子更新 JSONL（按 id），再提交 SQLite；随后重新查询，因而中断/超时
  后可直接重跑续上（已写 JSONL 未写 DB 的行会被重新选中，W 缓存命中，不重复计费）；
- 429/配额/超时由 W 评分器快速失败：中止剩余组，已成功组已提交；重跑继续。

用法：
  python scripts/backfill_w_rubric.py --limit 100        # 先试 100 条
  python scripts/backfill_w_rubric.py                    # 回填全部 LEGACY
  python scripts/backfill_w_rubric.py --dry-run
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from models import NewsItem
from utils.config import load_config, resolve_path
from utils.importance_rubric import BAND_TO_IMPORTANCE, LEGACY_BAND, RED_BAND
from utils.information_weight_shadow import InformationWeightShadow
from utils.jsonl_io import file_lock, write_lines_atomic
from utils.llm_client import LLMClient, resolve_api_key_with_source

ORDERS = {
    "importance": "importance DESC, id ASC",
    "id": "id ASC",
    "publish_time": "publish_time ASC, id ASC",
}


def _dumps_line(obj: dict) -> str:
    line = json.dumps(obj, ensure_ascii=False)
    return line.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _item_from_row(row: sqlite3.Row) -> NewsItem:
    return NewsItem(
        id=str(row["source_id"]),
        source=row["source"] or "",
        source_name=row["source_name"] or "",
        title=row["title"] or "",
        content=row["content"] or "",
        publish_time=float(row["publish_time"] or 0),
        importance=int(row["importance"] or 0),
    )


def _map_scored_item(item: NewsItem) -> bool:
    """把已挂回 item 的 W 映射成 importance；返回是否成功映射。"""
    band = str(getattr(item, "info_weight_band", "") or "").upper()
    why = str(getattr(item, "info_weight_reason", "") or "")
    if band == RED_BAND:
        item.importance = 0
        item.importance_band = RED_BAND
        item.importance_reason = f"W-rubric RED 红旗：{why}"
        return True
    if band in BAND_TO_IMPORTANCE:
        item.importance = BAND_TO_IMPORTANCE[band]
        item.importance_band = band
        item.importance_reason = f"W-rubric {band} → {item.importance}星：{why}"
        return True
    return False


def _update_jsonl_for_items(jsonl_dir: Path, items: list[NewsItem]) -> dict:
    """先按日期文件原子更新 JSONL；找不到的行 fallback 扫其余文件。"""
    by_file: dict[str, dict[str, NewsItem]] = {}
    for it in items:
        ts = float(it.publish_time or 0)
        day = datetime.fromtimestamp(ts).strftime("%Y%m%d") if ts > 0 else ""
        if day:
            by_file.setdefault(f"news_{day}.jsonl", {})[str(it.id)] = it

    changed = 0
    found: set[str] = set()
    files: list[str] = []
    processed_files: set[Path] = set()

    def apply_file(path: Path, mapping: dict[str, NewsItem]) -> None:
        nonlocal changed
        if not path.exists():
            return
        with file_lock(path):
            raw = path.read_text(encoding="utf-8").split("\n")
            out = []
            n = 0
            for line in raw:
                if not line.strip():
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    out.append(line)
                    continue
                it = mapping.get(str(rec.get("id", "")))
                if it is None:
                    out.append(line)
                    continue
                rec["importance"] = int(it.importance)
                rec["importance_reason"] = str(it.importance_reason or "")
                rec["importance_band"] = str(it.importance_band or "")
                rec["info_weight"] = float(it.info_weight or 0)
                rec["info_weight_band"] = str(it.info_weight_band or "")
                rec["info_weight_reason"] = str(it.info_weight_reason or "")
                n += 1
                found.add(str(it.id))
                out.append(_dumps_line(rec))
            if n:
                write_lines_atomic(path, out)
                changed += n
                files.append(path.name)

    for name, mapping in by_file.items():
        path = jsonl_dir / name
        processed_files.add(path)
        apply_file(path, mapping)

    # 日期推断没命中的（publish_time 与文件日期不一致/缺失）：扫描剩余文件
    missing_after = {str(it.id): it for it in items if str(it.id) not in found}
    if missing_after:
        for path in sorted(jsonl_dir.glob("news_*.jsonl")):
            if path in processed_files:
                continue
            apply_file(path, missing_after)
            missing_after = {sid: it for sid, it in missing_after.items() if sid not in found}
            if not missing_after:
                break
    return {"changed": changed, "found": len(found), "files": sorted(set(files)),
            "missing": len(items) - len(found)}


def _update_db(db_path: Path, items: list[NewsItem], db_ids: list[int]) -> int:
    params = [
        (int(it.importance), str(it.importance_reason or ""), str(it.importance_band or ""),
         float(it.info_weight or 0), str(it.info_weight_band or ""),
         str(it.info_weight_reason or ""), int(db_id))
        for it, db_id in zip(items, db_ids)
    ]
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.executemany(
            "UPDATE news SET importance=?, importance_reason=?, importance_band=?, "
            "info_weight=?, info_weight_band=?, info_weight_reason=? "
            "WHERE id=? AND importance_band=?",
            [p + (LEGACY_BAND,) for p in params],
        )
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def _select_rows(db_path: Path, limit: int, order: str) -> list[sqlite3.Row]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(
            f"SELECT * FROM news WHERE importance_band=? ORDER BY {ORDERS[order]} LIMIT ?",
            (LEGACY_BAND, int(limit)),
        ).fetchall()
    finally:
        conn.close()


def _count_legacy(db_path: Path) -> int:
    conn = sqlite3.connect(db_path)
    try:
        return int(conn.execute(
            "SELECT COUNT(*) FROM news WHERE importance_band=?", (LEGACY_BAND,)
        ).fetchone()[0])
    finally:
        conn.close()


async def run(args) -> dict:
    cfg = load_config(args.config)
    llm_cfg = dict(cfg.get("llm") or {})
    wcfg = dict(cfg.get("information_weight") or {})
    api_key, key_source = resolve_api_key_with_source(llm_cfg)
    if not api_key:
        raise RuntimeError("未配置 LLM API Key（QWEN_TOKEN_PLAN_API_KEY 等）")
    wcfg["results_dir"] = resolve_path(wcfg.get("results_dir", "./output/information_weight"))
    if args.concurrency:
        wcfg["concurrency"] = args.concurrency
    if args.batch_size:
        wcfg["batch_size"] = args.batch_size
    wcfg.setdefault("max_retries", 0)
    wcfg.setdefault("timeout", 90)
    wcfg.setdefault("max_failures", 3)

    client = LLMClient(
        api_key=api_key,
        base_url=llm_cfg.get("base_url", ""),
        model=llm_cfg.get("model", "qwen4-max"),
        provider=llm_cfg.get("provider", "openai"),
        max_tokens=int(wcfg.get("max_tokens", 4000)),
        temperature=float(wcfg.get("temperature", 0.0)),
        extra_body=llm_cfg.get("extra_body") or None,
        pricing=llm_cfg.get("pricing") or None,
        max_retries=int(wcfg.get("max_retries", 0) or 0),
        timeout=float(wcfg.get("timeout", 90) or 90),
    )
    analyzer = InformationWeightShadow(client, wcfg)

    db_path = Path(args.db)
    jsonl_dir = Path(args.jsonl_dir)
    total_before = _count_legacy(db_path)
    started = time.time()
    summary = {
        "before": total_before, "selected": 0, "scored": 0, "updated_db": 0,
        "updated_jsonl": 0, "chunks": 0, "aborted": False,
        "aborted_reason": "", "elapsed": 0.0, "remaining": total_before,
    }
    print(f"[backfill] legacy={total_before} key_source={key_source} model={llm_cfg.get('model')} "
          f"order={args.order} chunk={args.chunk_size} limit={args.limit or 'all'} "
          f"batch={wcfg.get('batch_size')} concurrency={wcfg.get('concurrency')}", flush=True)

    while args.limit == 0 or summary["selected"] < args.limit:
        rows = _select_rows(db_path, min(args.chunk_size, (args.limit - summary["selected"])
                                         if args.limit else args.chunk_size), args.order)
        if not rows:
            break
        items = [_item_from_row(r) for r in rows]
        db_ids = [int(r["id"]) for r in rows]
        stats = await analyzer.analyze_items(items, all_items=True)
        t0 = time.time()
        mapped = [it for it in items if _map_scored_item(it)]
        jstat = _update_jsonl_for_items(jsonl_dir, mapped) if mapped else {
            "changed": 0, "found": 0, "files": [], "missing": 0}
        # 按 source_id 对应回 DB 主键，避免 mapped 顺序与 rows 不一致
        id_by_sid = {str(r["source_id"]): int(r["id"]) for r in rows}
        db_changed = _update_db(db_path, mapped, [id_by_sid[str(it.id)] for it in mapped]) if mapped else 0
        summary["chunks"] += 1
        summary["selected"] += len(items)
        summary["scored"] += len(mapped)
        summary["updated_db"] += db_changed
        summary["updated_jsonl"] += jstat["changed"]
        summary["remaining"] = _count_legacy(db_path)
        summary["elapsed"] = round(time.time() - started, 1)
        print(f"[backfill] chunk={summary['chunks']} selected={len(items)} scored={len(mapped)} "
              f"db={db_changed} jsonl={jstat['changed']} | total_scored={summary['scored']}/"
              f"{summary['selected']} remaining={summary['remaining']} "
              f"aborted={stats.get('aborted')} ({summary['elapsed']}s)", flush=True)
        if stats.get("aborted"):
            summary["aborted"] = True
            summary["aborted_reason"] = str(stats.get("aborted_reason") or "")
            break
        if not mapped:
            print("[backfill] 本组无任何 W 结果，停止以避免原地循环", flush=True)
            break
    summary["elapsed"] = round(time.time() - started, 1)
    summary["remaining"] = _count_legacy(db_path)
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    ap.add_argument("--db", default=str(ROOT / "data" / "news.db"))
    ap.add_argument("--jsonl-dir", default=str(ROOT / "output" / "news"))
    ap.add_argument("--chunk-size", type=int, default=100, help="每组条数（提交/续跑单位）")
    ap.add_argument("--limit", type=int, default=0, help="本次最多处理多少条；0=全部剩余")
    ap.add_argument("--concurrency", type=int, default=0, help="覆盖 config 的 W 并发")
    ap.add_argument("--batch-size", type=int, default=0, help="覆盖 config 的 W 批大小")
    ap.add_argument("--order", choices=sorted(ORDERS), default="importance")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if args.dry_run:
        print(json.dumps({
            "legacy": _count_legacy(Path(args.db)),
            "order": args.order,
            "limit": args.limit,
        }, ensure_ascii=False))
        return 0
    try:
        summary = asyncio.run(run(args))
    except KeyboardInterrupt:
        print("[backfill] interrupted; 已完成组已提交，可重跑续上", flush=True)
        return 130
    print("[backfill] done " + json.dumps(summary, ensure_ascii=False), flush=True)
    return 2 if summary.get("aborted") else 0


if __name__ == "__main__":
    raise SystemExit(main())
