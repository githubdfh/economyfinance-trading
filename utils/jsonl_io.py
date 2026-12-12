"""JSONL 跨进程锁与原子写入工具。"""
import os
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

try:
    import msvcrt
except ImportError:  # pragma: no cover
    msvcrt = None


@contextmanager
def file_lock(path: Path, timeout: float = 30.0):
    """与 JsonFileStorage 相同语义的跨进程文件锁。"""
    path = Path(path)
    lock_path = path.with_name(path.name + ".lock")
    lock_file = open(lock_path, "a+b")
    try:
        if msvcrt is not None:
            lock_file.seek(0, os.SEEK_END)
            if lock_file.tell() == 0:
                lock_file.write(b"\0")
                lock_file.flush()
            lock_file.seek(0)
            deadline = time.time() + timeout
            while True:
                try:
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.time() >= deadline:
                        raise TimeoutError(f"等待 JSONL 文件锁超时: {path.name}")
                    time.sleep(0.1)
        else:  # pragma: no cover
            import fcntl
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            if msvcrt is not None:
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            else:  # pragma: no cover
                import fcntl
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        lock_file.close()


def write_lines_atomic(path: Path, lines: list[str]) -> None:
    """唯一临时文件 + 原子替换；调用方必须已持有 file_lock。"""
    path = Path(path)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
        f.flush()
        os.fsync(f.fileno())
    for attempt in range(8):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 7:
                raise
            time.sleep(0.2 * (attempt + 1))
