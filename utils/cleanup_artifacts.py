"""清理 Excel/JSONL 运行产生的临时与降级文件。"""
import argparse
import time
from pathlib import Path

from loguru import logger


PATTERNS = (
    "*_locked_*.xlsx",
    "*_partial_*.xlsx",
    "*.stale",
    "*.tmp",
)


def find_artifacts(root: Path, days: float = 7.0) -> list[Path]:
    cutoff = time.time() - max(0.0, days) * 86400
    found = []
    for pattern in PATTERNS:
        for path in root.rglob(pattern):
            if not path.is_file():
                continue
            try:
                if path.stat().st_mtime <= cutoff:
                    found.append(path)
            except OSError:
                continue
    return sorted(set(found))


def cleanup(root: Path, days: float = 7.0, apply: bool = False) -> dict:
    targets = find_artifacts(root, days)
    removed = 0
    for path in targets:
        if apply:
            try:
                path.unlink()
                removed += 1
            except OSError as e:
                logger.warning(f"[清理] 删除失败 {path}: {e}")
        else:
            logger.info(f"[清理预览] {path}")
    return {"found": len(targets), "removed": removed, "applied": apply}


def main():
    parser = argparse.ArgumentParser(description="清理 *_locked/_partial/.stale/.tmp")
    parser.add_argument("--dir", default="output")
    parser.add_argument("--days", type=float, default=7.0)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    result = cleanup(Path(args.dir), args.days, args.apply)
    logger.info(
        f"[清理] 找到 {result['found']} 个，删除 {result['removed']} 个"
        f"（{'已执行' if args.apply else '预览'}）"
    )


if __name__ == "__main__":
    main()
