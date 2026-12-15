"""
JSON 文件存储 - 按天归档
"""
import json
import os
import time
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import List

from loguru import logger

from models import NewsItem

try:
    import msvcrt  # Windows
except ImportError:  # pragma: no cover
    msvcrt = None


def _dumps_line(obj: dict) -> str:
    """
    序列化为"一行 JSON"。

    U+2028/U+2029 在 JSON 字符串里合法，但 str.splitlines() 会把它们
    当换行；一旦用 splitlines() 读文件再写回，就会把一条记录拆成多行，
    造成 JSONL 损坏。这里显式转义，保证一条记录永远只占一行。
    """
    line = json.dumps(obj, ensure_ascii=False)
    return line.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


class JsonFileStorage:
    """按日期归档的 JSON 行存储"""

    def __init__(self, output_dir: str = "./output/news"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        # 每天文件已收录的 (source, id)，避免跨进程重复追加同一篇
        self._known_keys: dict = {}
        # 每个文件上次读到哪儿（字节偏移），用于增量刷新
        self._known_sig: dict = {}
        # 跨日期全局索引：同一 source+id 不能出现在两个日期的 JSONL 里
        self._global_keys = None
        self._thread_lock = threading.RLock()

    def _get_file(self, dt: datetime) -> Path:
        return self.output_dir / f"news_{dt.strftime('%Y%m%d')}.jsonl"

    @contextmanager
    def _file_lock(self, path: Path, timeout: float = 30.0):
        """跨进程锁：避免多个 run 同时改写同一个 JSONL。"""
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
            else:  # pragma: no cover - 非 Windows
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

    @staticmethod
    def _replace_with_retry(tmp: Path, path: Path, attempts: int = 10) -> None:
        for i in range(attempts):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if i == attempts - 1:
                    raise
                time.sleep(0.2 * (i + 1))

    def _get_known_keys(self, path: Path, refresh: bool = False) -> set:
        """懒加载当天文件里已有的 (source, id)；refresh=True 时增量刷新。

        只读上次偏移之后新增的字节。以前每次都整文件重读重解析，6MB 的日文件
        每存一条就解析一遍，是 O(n²)。
        """
        keys = self._known_keys.get(path)
        if keys is None:
            keys = set()
            self._known_keys[path] = keys
            self._known_sig[path] = 0
        if not refresh:
            return keys

        try:
            size = path.stat().st_size
        except OSError:
            self._known_sig[path] = 0
            return keys
        last = self._known_sig.get(path, 0)
        if size < last:
            # 文件被重写/替换（update_item 走临时文件替换），全量重建
            keys.clear()
            last = 0
        if size == last:
            return keys
        try:
            with open(path, "rb") as fh:
                fh.seek(last)
                chunk = fh.read(size - last)
        except OSError as e:
            logger.warning(f"读取JSON文件失败（跳过跨进程去重）: {e}")
            return keys

        cut = chunk.rfind(b"\n")
        if cut < 0:
            # 还没有完整的一行（另一个进程可能正在写），下次再读
            return keys
        body = chunk[: cut + 1]
        # 只按 \n 切分：不能用 splitlines()，它会把内容里的
        # U+2028 也当换行，导致一条 JSON 被误判成多行。
        for line in body.decode("utf-8", errors="replace").split("\n"):
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            keys.add((d.get("source"), d.get("id")))
        self._known_sig[path] = last + cut + 1
        return keys

    def _get_global_keys(self) -> set:
        """扫描整个输出目录，建立跨日期的 source+id 索引。"""
        if self._global_keys is not None:
            return self._global_keys
        keys = set()
        for path in self.output_dir.glob("news_*.jsonl"):
            try:
                for line in path.read_text(encoding="utf-8").split("\n"):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    if d.get("source") and d.get("id"):
                        keys.add((d["source"], d["id"]))
            except OSError:
                continue
        self._global_keys = keys
        return keys

    async def save(self, item: NewsItem) -> bool:
        """追加写入当天的 jsonl 文件（同一 source+id 只写一次）"""
        try:
            dt = item.publish_datetime if item.publish_time else datetime.now()
            filepath = self._get_file(dt)

            with self._thread_lock, self._file_lock(filepath):
                # 必须重新读文件：另一个进程可能刚追加了同一 source+id
                known = self._get_known_keys(filepath, refresh=True)
                key = (item.source, item.id)
                if item.id and key in known:
                    return False
                global_keys = self._get_global_keys()
                if item.id and key in global_keys:
                    return False

                line = _dumps_line(item.to_dict()) + "\n"
                with open(filepath, "a", encoding="utf-8", newline="") as f:
                    f.write(line)
                if item.id:
                    known.add(key)
                    global_keys.add(key)
                return True
        except Exception as e:
            logger.error(f"写入JSON文件失败: {e}")
            return False

    async def save_batch(self, items: List[NewsItem]) -> int:
        count = 0
        for item in items:
            if await self.save(item):
                count += 1
        return count

    def update_item(self, item: NewsItem) -> bool:
        """
        用最新内容覆盖当天 JSONL 中对应的一条记录（用于多平台折叠信息更新）。

        只改动命中的那一行，其余行原样保留；先写临时文件再替换，避免写坏。
        """
        if not item.id:
            return False

        dt = item.publish_datetime if item.publish_time else datetime.now()
        path = self._get_file(dt)
        if not path.exists():
            return False

        with self._thread_lock, self._file_lock(path):
            try:
                with open(path, "r", encoding="utf-8", newline="") as f:
                    lines = f.read().split("\n")
                lines = [line[:-1] if line.endswith("\r") else line for line in lines]
                if lines and lines[-1] == "":
                    lines.pop()
            except (OSError, UnicodeDecodeError) as e:
                logger.error(f"读取JSON文件失败: {e}")
                return False

            changed = False
            for i, line in enumerate(lines):
                try:
                    record = json.loads(line)
                except (TypeError, ValueError):
                    continue
                if (
                    str(record.get("id")) == str(item.id)
                    and str(record.get("source")) == str(item.source)
                ):
                    record["folded_sources"] = item.folded_sources
                    record["folded_count"] = item.folded_count
                    record["is_multi_source"] = item.is_multi_source
                    record["is_multi"] = item.is_multi_source
                    if item.importance_reason:
                        record["importance_reason"] = item.importance_reason
                    if getattr(item, "info_weight_band", ""):
                        record["info_weight"] = float(item.info_weight or 0)
                        record["info_weight_band"] = item.info_weight_band
                        record["info_weight_reason"] = item.info_weight_reason or ""
                    if getattr(item, "importance_band", ""):
                        record["importance"] = int(item.importance or 0)
                        record["importance_reason"] = item.importance_reason or ""
                        record["importance_band"] = item.importance_band
                    new_line = _dumps_line(record)
                    if line != new_line:
                        lines[i] = new_line
                        changed = True
                    break

            if not changed:
                return False

            tmp = path.with_name(f"{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
            try:
                with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                    f.write("\n".join(lines) + "\n")
                self._replace_with_retry(tmp, path)
            except OSError as e:
                logger.error(f"更新JSON文件失败: {e}")
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
                return False
            return True

    def update_items_batch(self, items: List[NewsItem]) -> int:
        """批量版 update_item：一天的文件只读一次、只重写一次。

        折叠时每次 update_item 都要把 6MB 的日文件 parse 一遍、整写一遍，
        一场 1699 次折叠就是 1699 次全文件读写。这里按文件分组后一次性改完。
        """
        groups: dict = {}
        for item in items:
            if not item.id:
                continue
            dt = item.publish_datetime if item.publish_time else datetime.now()
            groups.setdefault(self._get_file(dt), []).append(item)

        updated = 0
        for path, group in groups.items():
            if not path.exists():
                continue
            with self._thread_lock, self._file_lock(path):
                try:
                    with open(path, "r", encoding="utf-8", newline="") as f:
                        lines = f.read().split("\n")
                    lines = [line[:-1] if line.endswith("\r") else line for line in lines]
                    if lines and lines[-1] == "":
                        lines.pop()
                except (OSError, UnicodeDecodeError) as e:
                    logger.error(f"读取JSON文件失败: {e}")
                    continue

                index = {}
                for i, line in enumerate(lines):
                    try:
                        record = json.loads(line)
                    except (TypeError, ValueError):
                        continue
                    index[(str(record.get("id")), str(record.get("source")))] = i

                changed = False
                for item in group:
                    pos = index.get((str(item.id), str(item.source)))
                    if pos is None:
                        continue
                    try:
                        record = json.loads(lines[pos])
                    except (TypeError, ValueError):
                        continue
                    record["folded_sources"] = item.folded_sources
                    record["folded_count"] = item.folded_count
                    record["is_multi_source"] = item.is_multi_source
                    record["is_multi"] = item.is_multi_source
                    if item.importance_reason:
                        record["importance_reason"] = item.importance_reason
                    if getattr(item, "info_weight_band", ""):
                        record["info_weight"] = float(item.info_weight or 0)
                        record["info_weight_band"] = item.info_weight_band
                        record["info_weight_reason"] = item.info_weight_reason or ""
                    if getattr(item, "importance_band", ""):
                        record["importance"] = int(item.importance or 0)
                        record["importance_reason"] = item.importance_reason or ""
                        record["importance_band"] = item.importance_band
                    new_line = _dumps_line(record)
                    if new_line != lines[pos]:
                        lines[pos] = new_line
                        changed = True
                        updated += 1
                if not changed:
                    continue
                tmp = path.with_name(f"{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
                try:
                    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                        f.write("\n".join(lines) + "\n")
                    self._replace_with_retry(tmp, path)
                    # 文件被整体替换，缓存的增量偏移作废
                    self._known_sig[path] = 0
                except OSError as e:
                    logger.error(f"更新JSON文件失败: {e}")
                    try:
                        tmp.unlink(missing_ok=True)
                    except OSError:
                        pass
        return updated
