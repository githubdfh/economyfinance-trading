"""
JSON 文件存储 - 按天归档
"""
import json
import os
from datetime import datetime
from pathlib import Path
from typing import List

from loguru import logger

from models import NewsItem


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

    def _get_file(self, dt: datetime) -> Path:
        return self.output_dir / f"news_{dt.strftime('%Y%m%d')}.jsonl"

    def _get_known_keys(self, path: Path) -> set:
        """懒加载当天文件里已有的 (source, id)"""
        keys = self._known_keys.get(path)
        if keys is None:
            keys = set()
            if path.exists():
                try:
                    # 只按 \n 切分：不能用 splitlines()，它会把内容里的
                    # U+2028 也当换行，导致一条 JSON 被误判成多行。
                    for line in path.read_text(encoding="utf-8").split("\n"):
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            d = json.loads(line)
                        except ValueError:
                            continue
                        keys.add((d.get("source"), d.get("id")))
                except OSError as e:
                    logger.warning(f"读取JSON文件失败（跳过跨进程去重）: {e}")
            self._known_keys[path] = keys
        return keys

    async def save(self, item: NewsItem) -> bool:
        """追加写入当天的 jsonl 文件（同一 source+id 只写一次）"""
        try:
            dt = item.publish_datetime if item.publish_time else datetime.now()
            filepath = self._get_file(dt)

            known = self._get_known_keys(filepath)
            key = (item.source, item.id)
            if item.id and key in known:
                return False

            line = _dumps_line(item.to_dict()) + "\n"
            with open(filepath, "a", encoding="utf-8") as f:
                f.write(line)
            if item.id:
                known.add(key)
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

        try:
            lines = path.read_text(encoding="utf-8").split("\n")
            if lines and lines[-1] == "":
                lines.pop()
        except OSError as e:
            logger.error(f"读取JSON文件失败: {e}")
            return False

        needle_id = f'"id": "{item.id}"'
        needle_source = f'"source": "{item.source}"'
        new_line = _dumps_line(item.to_dict())

        changed = False
        for i, line in enumerate(lines):
            if needle_id in line and needle_source in line:
                if line != new_line:
                    lines[i] = new_line
                    changed = True
                break

        if not changed:
            return False

        try:
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
            tmp.replace(path)
        except OSError as e:
            logger.error(f"更新JSON文件失败: {e}")
            return False
        return True
