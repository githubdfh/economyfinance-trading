"""存储层回归测试：JSONL 局部更新不能抹掉其他字段。"""
import json
import tempfile
import unittest
from pathlib import Path

from models import NewsItem
from storage.json_storage import JsonFileStorage


class StorageTest(unittest.IsolatedAsyncioTestCase):
    async def test_update_item_preserves_other_fields(self):
        out = tempfile.mkdtemp()
        storage = JsonFileStorage(output_dir=out)
        item = NewsItem(
            id="1", source="x", source_name="x", title="标题",
            content="正文", url="https://example.com",
            publish_time=1765000000, importance=4,
            importance_reason="原始原因", raw_data={"k": "v"},
            related_stocks=["600000"], tags=["a"],
        )
        self.assertTrue(await storage.save(item))

        partial = NewsItem(
            id="1", source="x", source_name="x", title="标题",
            content="正文", publish_time=item.publish_time,
            folded_sources=[{"source": "y", "source_name": "Y"}],
            folded_count=1, is_multi_source=True,
        )
        self.assertTrue(storage.update_item(partial))

        path = next(Path(out).glob("news_*.jsonl"))
        record = json.loads(path.read_text(encoding="utf-8").strip())
        self.assertEqual(record["raw_data"], {"k": "v"})
        self.assertEqual(record["related_stocks"], ["600000"])
        self.assertEqual(record["tags"], ["a"])
        self.assertEqual(record["importance_reason"], "原始原因")
        self.assertEqual(record["folded_count"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
