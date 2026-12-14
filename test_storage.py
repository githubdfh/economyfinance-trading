"""存储层回归测试：JSONL 局部更新不能抹掉其他字段。"""
import json
import tempfile
import time
import unittest
from pathlib import Path

from models import NewsItem
from storage.json_storage import JsonFileStorage
from storage.sqlite_storage import SQLiteStorage


class StorageTest(unittest.IsolatedAsyncioTestCase):
    async def test_sqlite_save_duplicate_and_fold(self):
        out = Path(tempfile.mkdtemp()) / "news.db"
        storage = SQLiteStorage(db_path=str(out))
        await storage.init_db()
        item = NewsItem(
            id="s1", source="x", source_name="x", title="标题",
            content="正文", publish_time=time.time(),
        )
        self.assertTrue(await storage.save(item))
        self.assertFalse(await storage.save(item))

        item.folded_sources = [{"source": "y", "source_name": "Y"}]
        item.folded_count = 1
        item.is_multi_source = True
        self.assertTrue(await storage.update_fold(item))
        rows = await storage.query_recent(hours=1, limit=10)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["folded_count"], 1)
        self.assertTrue(rows[0]["is_multi"])
        await storage.close()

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


    async def test_sqlite_update_fold_batch(self):
        out = Path(tempfile.mkdtemp()) / "news.db"
        storage = SQLiteStorage(db_path=str(out))
        await storage.init_db()
        items = [
            NewsItem(id=f"b{i}", source="x", source_name="x", title=f"标题{i}",
                     content="正文", publish_time=time.time())
            for i in range(3)
        ]
        for item in items:
            await storage.save(item)
        for item in items:
            item.folded_count = 2
            item.is_multi_source = True
            item.folded_sources = [{"source": "y"}]
        self.assertEqual(await storage.update_fold_batch(items), 3)
        rows = await storage.query_recent(hours=1, limit=10)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r["folded_count"] == 2 for r in rows))
        self.assertTrue(all(r["is_multi"] for r in rows))
        await storage.close()

    async def test_jsonl_update_items_batch(self):
        out = tempfile.mkdtemp()
        storage = JsonFileStorage(output_dir=out)
        items = [
            NewsItem(id=f"j{i}", source="x", source_name="x", title=f"标题{i}",
                     content="正文", publish_time=time.time(),
                     raw_data={"keep": i})
            for i in range(3)
        ]
        for item in items:
            await storage.save(item)
        for item in items:
            item.folded_count = 2
            item.is_multi_source = True
            item.folded_sources = [{"source": "y"}]
        self.assertEqual(storage.update_items_batch(items), 3)
        path = next(Path(out).glob("news_*.jsonl"))
        records = [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line.strip()]
        self.assertEqual(len(records), 3)
        by_id = {r["id"]: r for r in records}
        for i in range(3):
            self.assertEqual(by_id[f"j{i}"]["folded_count"], 2)
            self.assertTrue(by_id[f"j{i}"]["is_multi"])
            self.assertEqual(by_id[f"j{i}"]["raw_data"], {"keep": i})

if __name__ == "__main__":
    unittest.main(verbosity=2)
