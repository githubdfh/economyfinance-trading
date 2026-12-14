"""清理 Excel/JSONL 运行产生的临时与降级文件。"""
import argparse
import os
import time
from pathlib import Path

from loguru import logger


PATTERNS = (
    "*_locked_*.xlsx",
    "*_partial_*.xlsx",
    "*.stale",
    "*.tmp",
)

# jsonl_io.file_lock() 用完不删锁文件，每个写过的日期都会留一个 0 字节残留。
# 只有「没有进程持有」且「安静了足够久」的锁才删，避免删掉正在用的锁。
LOCK_SUFFIX = ".lock"
LOCK_GRACE_SECONDS = 60.0


def _lock_is_free(path: Path) -> bool:
    """能否独占打开锁文件；能独占说明没有进程持有它。"""
    try:
        # 只读打开：探测本身不能写文件，否则 mtime 被刷新，第二轮探测就漏掉了
        with open(path, "r+b") as handle:
            handle.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            except OSError:
                return False
            return True
    except OSError:
        return False


def find_stale_locks(root: Path, grace: float = LOCK_GRACE_SECONDS) -> list:
    """返回既没被持有、又已经安静了 grace 秒的锁文件。"""
    cutoff = time.time() - max(0.0, grace)
    found = []
    for path in root.rglob(f"*{LOCK_SUFFIX}"):
        if not path.is_file():
            continue
        try:
            if path.stat().st_mtime > cutoff:
                continue
            if not _lock_is_free(path):
                continue
        except OSError:
            continue
        found.append(path)
    return sorted(found)


def find_artifacts(root: Path, days: float = 7.0) -> list:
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


def cleanup(
    root: Path,
    days: float = 7.0,
    apply: bool = False,
    include_locks: bool = True,
) -> dict:
    targets = find_artifacts(root, days)
    locks = find_stale_locks(root) if include_locks else []
    removed = 0
    locks_removed = 0
    plan = [(path, False) for path in targets] + [(path, True) for path in locks]
    for path, is_lock in plan:
        if apply:
            try:
                path.unlink()
                removed += 1
                if is_lock:
                    locks_removed += 1
            except OSError as e:
                logger.warning(f"[清理] 删除失败 {path}: {e}")
        else:
            logger.info(f"[清理预览] {path}")
    return {
        "found": len(targets) + len(locks),
        "removed": removed,
        "applied": apply,
        "locks_found": len(locks),
        "locks_removed": locks_removed,
    }


def archive(
    root: Path,
    label: str = "superseded",
    days: float = 7.0,
    apply: bool = False,
    stamp: str = "",
) -> dict:
    """把过期临时文件移到 archive/<label>_<时间戳>/，而不是删掉。"""
    targets = find_artifacts(root, days)
    batch = stamp or time.strftime("%Y%m%d_%H%M%S")
    dest = root / "archive" / f"{label}_{batch}"
    moved = 0
    for path in targets:
        if not apply:
            logger.info(f"[归档预览] {path} -> {dest}")
            continue
        try:
            dest.mkdir(parents=True, exist_ok=True)
            path.replace(dest / path.name)
            moved += 1
        except OSError as e:
            logger.warning(f"[归档] 移动失败 {path}: {e}")
    return {
        "found": len(targets),
        "moved": moved,
        "applied": apply,
        "dest": str(dest),
    }


def main():
    parser = argparse.ArgumentParser(
        description="清理 *_locked/_partial/.stale/.tmp 与陈旧 .lock"
    )
    parser.add_argument("--dir", default="output")
    parser.add_argument("--days", type=float, default=7.0)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--no-locks", action="store_true", help="不处理 .lock 残留")
    parser.add_argument(
        "--archive-to",
        default="",
        metavar="LABEL",
        help="不删除，移到 archive/<LABEL>_<时间戳>/ 下",
    )
    args = parser.parse_args()
    root = Path(args.dir)
    if args.archive_to:
        result = archive(root, args.archive_to, args.days, args.apply)
        logger.info(
            f"[归档] 找到 {result['found']} 个，移动 {result['moved']} 个"
            f" -> {result['dest']}（{'已执行' if result['applied'] else '预览'}）"
        )
        return
    result = cleanup(root, args.days, args.apply, include_locks=not args.no_locks)
    logger.info(
        f"[清理] 找到 {result['found']} 个"
        f"（其中 .lock {result['locks_found']} 个），删除 {result['removed']} 个"
        f"（{'已执行' if result['applied'] else '预览'}）"
    )


if __name__ == "__main__":
    main()
