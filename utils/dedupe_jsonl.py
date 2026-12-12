#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
JSONL 归档去重工具

按 (source, id) 去重，同一篇只保留一条：
- 优先保留带多平台折叠信息的那条（folded_sources 非空）
- 都没有折叠信息时保留最后写入的那条
- 无法解析的行、缺少 id 的行原样保留

用法:
  python -m utils.dedupe_jsonl                    # 预览（不修改）
  python -m utils.dedupe_jsonl --apply            # 实际去重
  python -m utils.dedupe_jsonl --dir output/news --apply
"""
import argparse
import json
from pathlib import Path
from typing import List, Tuple

from loguru import logger

from utils.jsonl_io import file_lock, write_lines_atomic


def dedupe_lines(lines: List[str]) -> Tuple[List[str], int, int]:
    """返回 (去重后的行, 原行数, 删除行数)，保留首次出现的位置"""
    order: List[str] = []
    index = {}          # (source, id) -> 在 order 中的下标
    removed = 0

    for raw in lines:
        raw = raw.strip()
        if not raw:
            removed += 1
            continue

        try:
            rec = json.loads(raw)
        except ValueError:
            order.append(raw)          # 坏行原样保留
            continue

        if not rec.get("id"):
            order.append(raw)          # 没有 id 无法判重，保留
            continue

        key = (rec.get("source"), rec.get("id"))
        folded = len(rec.get("folded_sources") or [])

        if key not in index:
            index[key] = len(order)
            order.append(raw)
            continue

        # 同一篇重复：保留折叠信息更完整的那条
        pos = index[key]
        try:
            old = json.loads(order[pos])
        except ValueError:
            old = {}
        if folded >= len(old.get("folded_sources") or []):
            order[pos] = raw
        removed += 1

    return order, len(lines), removed


def dedupe_file(path: Path, apply: bool = False) -> dict:
    if apply:
        with file_lock(path):
            return _dedupe_file_locked(path, apply=True)
    return _dedupe_file_locked(path, apply=False)


def _dedupe_file_locked(path: Path, apply: bool) -> dict:
    # 只按 \n 切分，避免把 JSON 字符串内的 U+2028 当成换行拆坏记录
    lines = [l for l in path.read_text(encoding="utf-8").split("\n") if l.strip()]
    out, before, removed = dedupe_lines(lines)
    if apply and removed > 0:
        write_lines_atomic(path, out)
    return {"file": path.name, "before": before, "after": len(out), "removed": removed}


def main():
    parser = argparse.ArgumentParser(description="按 (source, id) 去重 JSONL 归档")
    parser.add_argument("--dir", default="output/news", help="JSONL 目录（默认 output/news）")
    parser.add_argument("--apply", action="store_true", help="实际写入（默认只预览）")
    args = parser.parse_args()

    base = Path(args.dir)
    if not base.is_absolute():
        base = Path(__file__).resolve().parent.parent / base

    files = sorted(base.glob("*.jsonl"))
    if not files:
        print(f"没有找到 JSONL 文件: {base}")
        return

    total_removed = 0
    for f in files:
        stat = dedupe_file(f, apply=args.apply)
        total_removed += stat["removed"]
        if stat["removed"]:
            action = "已去重" if args.apply else "可去重"
            print(f"{action}: {stat['file']}  {stat['before']} -> {stat['after']} 行（删除 {stat['removed']}）")
        else:
            print(f"无重复: {stat['file']}  {stat['before']} 行")

    if args.apply:
        logger.info(f"JSONL 去重完成，共删除 {total_removed} 行")
    else:
        print(f"\n预览模式：共可删除 {total_removed} 行。加 --apply 实际执行。")


if __name__ == "__main__":
    main()
