"""收回中断的 W-rubric 待判定行：用旧 type5-v1.5 规则回填 LEGACY importance。

场景：W 评分因 429/配额耗尽或进程中断，DB/JSONL 留下 importance_band=''
且 importance_reason 以“待信息权重”开头的占位行。本脚本只做可审计的 fallback，
不调用 LLM；之后如额度恢复，可在 W 评分阶段重新覆盖。

用法：
  python scripts/repair_pending_importance.py            # dry-run
  python scripts/repair_pending_importance.py --apply    # 写回 DB + JSONL
  python scripts/repair_pending_importance.py --since 2026-12-17 --apply
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.importance_rubric import LEGACY_BAND
from utils.jsonl_io import file_lock, write_lines_atomic
from utils.rubric_v1 import classify as rubric_classify

PENDING_PREFIX = "待信息权重"


def _dumps_line(obj: dict) -> str:
    line = json.dumps(obj, ensure_ascii=False)
    return line.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _fallback(title: str, content: str) -> tuple[int, str]:
    try:
        decision = rubric_classify(title or "", content or "")
        return int(decision.level), (
            f"LEGACY fallback（W 中断后回填）rubric_v1 {decision.rule}：{decision.reason}"
        )
    except Exception as e:  # noqa: BLE001
        return 2, f"LEGACY fallback（W 中断后回填）失败，保留源字段: {e}"


def repair(db_path: Path, jsonl_dir: Path, since: str | None = None,
           apply: bool = False) -> dict:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    sql = ("SELECT id, source_id, title, content FROM news "
           "WHERE (importance_band='' OR importance_band IS NULL) "
           "AND importance_reason LIKE ?")
    params: list = [PENDING_PREFIX + "%"]
    if since:
        sql += " AND date(created_at,'unixepoch','localtime') >= ?"
        params.append(since)
    rows = conn.execute(sql, params).fetchall()
    mapping = {}
    db_updates = []
    for row in rows:
        level, reason = _fallback(row["title"], row["content"])
        val = {
            "importance": level,
            "importance_reason": reason,
            "importance_band": LEGACY_BAND,
        }
        mapping[str(row["source_id"])] = val
        db_updates.append((row["id"], val))
    stats = {"db_rows": len(rows), "jsonl_changed": 0, "db_changed": 0, "files": []}
    if apply and mapping:
        for row_id, val in db_updates:
            cur = conn.execute(
                "UPDATE news SET importance=?, importance_reason=?, importance_band=?, "
                "info_weight=0, info_weight_band='', info_weight_reason='' "
                "WHERE id=? AND (importance_band='' OR importance_band IS NULL) "
                "AND importance_reason LIKE ?",
                (val["importance"], val["importance_reason"], val["importance_band"],
                 row_id, PENDING_PREFIX + "%"),
            )
            stats["db_changed"] += cur.rowcount
        conn.commit()
    conn.close()

    if apply and mapping:
        for path in sorted(jsonl_dir.glob("news_*.jsonl")):
            with file_lock(path):
                raw = path.read_text(encoding="utf-8").split("\n")
                out = []
                changed = 0
                for line in raw:
                    if not line.strip():
                        continue
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        out.append(line)
                        continue
                    # JSONL 的 id 即 DB 的 source_id（如 jin10_20261218...）
                    val = mapping.get(str(rec.get("id", "")))
                    if val and (not rec.get("importance_band") or
                                str(rec.get("importance_reason", "")).startswith(PENDING_PREFIX)):
                        rec.update(val)
                        rec["info_weight"] = 0
                        rec["info_weight_band"] = ""
                        rec["info_weight_reason"] = ""
                        changed += 1
                        out.append(_dumps_line(rec))
                    else:
                        out.append(line)
                if changed:
                    write_lines_atomic(path, out)
                    stats["jsonl_changed"] += changed
                    stats["files"].append(path.name)
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=str(ROOT / "data" / "news.db"))
    ap.add_argument("--jsonl-dir", default=str(ROOT / "output" / "news"))
    ap.add_argument("--since", default=None, help="只处理 created_at 日期 >= YYYY-MM-DD")
    ap.add_argument("--apply", action="store_true", help="写回 SQLite 与 JSONL；默认 dry-run")
    args = ap.parse_args()
    t0 = time.time()
    stats = repair(Path(args.db), Path(args.jsonl_dir), args.since, args.apply)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    if not args.apply:
        print("dry-run：未写入。确认后加 --apply")
    print(f"elapsed={time.time()-t0:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
