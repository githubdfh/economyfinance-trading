#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
回填/审计重要性判定依据（importance_reason）。

- 只写依据，不改变历史 importance 等级；
- 如果按当前规则重算的等级与历史值不同，会在 reason 末尾注明，保留原值；
- 默认预览，加 --apply 才写文件/数据库。

用法:
  python -m utils.backfill_importance                 # 预览
  python -m utils.backfill_importance --apply         # 回填 JSONL + DB
  python -m utils.backfill_importance --apply --dates 20261204,20261205,20261206
  python -m utils.backfill_importance --apply --skip-db
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Optional

from utils.jsonl_io import file_lock, write_lines_atomic

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils.importance import score_record


def _dumps_line(obj: dict) -> str:
    line = json.dumps(obj, ensure_ascii=False)
    return line.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _reason_for(source: str, raw_data, title: str, stored: int) -> tuple[str, bool]:
    decision = score_record(source, raw_data, title)
    reason = decision.reason
    mismatch = decision.level != stored
    if mismatch:
        reason += (
            f"（历史等级={stored}；按当前规则重算={decision.level}，保留原值）"
        )
    return reason, mismatch


def process_jsonl(path: Path, apply: bool) -> dict:
    if apply:
        with file_lock(path):
            return _process_jsonl_locked(path, apply=True)
    lines = path.read_text(encoding="utf-8").split("\n")
    return _process_jsonl_locked(path, apply=False, lines=lines)


def _process_jsonl_locked(path: Path, apply: bool, lines=None) -> dict:
    if lines is None:
        lines = path.read_text(encoding="utf-8").split("\n")
    out = []
    changed = 0
    mismatch = 0
    bad = 0

    for line in lines:
        if not line.strip():
            continue
        try:
            d = json.loads(line)
        except ValueError:
            bad += 1
            out.append(line)
            continue

        source = d.get("source", "")
        stored = int(d.get("importance", 2) or 2)
        reason, is_mismatch = _reason_for(source, d.get("raw_data"), d.get("title", ""), stored)
        if is_mismatch:
            mismatch += 1
        if d.get("importance_reason") != reason:
            d["importance_reason"] = reason
            changed += 1
        out.append(_dumps_line(d))

    if apply and changed:
        write_lines_atomic(path, out)

    return {
        "file": path.name,
        "records": len(out),
        "changed": changed,
        "mismatch": mismatch,
        "bad": bad,
    }


def process_db(path: Path, apply: bool, dates: Optional[set] = None) -> dict:
    conn = sqlite3.connect(path)
    sql = "SELECT rowid, source, title, importance, raw_data, importance_reason FROM news"
    params = []
    if dates:
        day_strs = [f"{d[:4]}-{d[4:6]}-{d[6:]}" for d in sorted(dates)]
        sql += " WHERE date(publish_time,'unixepoch','+8 hours') IN (%s)" % (
            ",".join("?" for _ in day_strs)
        )
        params.extend(day_strs)
    rows = conn.execute(sql, params).fetchall()
    changed = 0
    mismatch = 0
    bad = 0
    updates = []

    for rowid, source, title, stored, raw_json, old_reason in rows:
        try:
            raw = json.loads(raw_json or "{}")
        except (TypeError, ValueError):
            raw = {}
            bad += 1
        stored = int(stored or 2)
        reason, is_mismatch = _reason_for(source, raw, title or "", stored)
        if is_mismatch:
            mismatch += 1
        if old_reason != reason:
            updates.append((reason, rowid))
            changed += 1

    if apply and updates:
        conn.executemany("UPDATE news SET importance_reason = ? WHERE rowid = ?", updates)
        conn.commit()

    conn.close()
    return {
        "records": len(rows),
        "changed": changed,
        "mismatch": mismatch,
        "bad": bad,
    }


def main():
    parser = argparse.ArgumentParser(description="回填重要性判定依据（不改变等级）")
    parser.add_argument("--dir", default="output/news", help="JSONL 目录")
    parser.add_argument("--db", default="data/news.db", help="SQLite 路径")
    parser.add_argument("--dates", default="", help="只处理这些日期，逗号分隔，如 20261204,20261205")
    parser.add_argument("--skip-db", action="store_true", help="不处理数据库")
    parser.add_argument("--apply", action="store_true", help="实际写入（默认预览）")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    jsonl_dir = Path(args.dir)
    if not jsonl_dir.is_absolute():
        jsonl_dir = root / jsonl_dir
    db_path = Path(args.db)
    if not db_path.is_absolute():
        db_path = root / db_path

    wanted = {x.strip() for x in args.dates.split(",") if x.strip()}
    files = sorted(jsonl_dir.glob("*.jsonl"))
    if wanted:
        files = [f for f in files if any(d in f.name for d in wanted)]

    if not files and args.skip_db:
        print(f"没有找到 JSONL 文件: {jsonl_dir}")
        return

    total = {"records": 0, "changed": 0, "mismatch": 0, "bad": 0}
    for path in files:
        stat = process_jsonl(path, args.apply)
        for k in total:
            total[k] += stat[k]
        if stat["changed"] or stat["mismatch"] or stat["bad"]:
            print(
                f"{'已回填' if args.apply else '可回填'}: {stat['file']}  "
                f"{stat['records']} 条，依据变更 {stat['changed']}，"
                f"等级不一致 {stat['mismatch']}，坏行 {stat['bad']}"
            )

    print(
        f"JSONL 合计: {total['records']} 条，依据变更 {total['changed']}，"
        f"等级不一致 {total['mismatch']}，坏行 {total['bad']}"
    )

    if not args.skip_db and db_path.exists():
        db_stat = process_db(db_path, args.apply, dates=wanted or None)
        print(
            f"DB: {db_stat['records']} 条，依据变更 {db_stat['changed']}，"
            f"等级不一致 {db_stat['mismatch']}，坏 raw_data {db_stat['bad']}"
        )
    elif not args.skip_db:
        print(f"DB 不存在，跳过: {db_path}")

    if not args.apply:
        print("预览模式：加 --apply 实际写入。")


if __name__ == "__main__":
    main()
