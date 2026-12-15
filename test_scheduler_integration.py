"""调度器 + SQLite + JSONL 的最小集成测试。"""
import tempfile
import time
import unittest
from pathlib import Path

import yaml

from models import NewsItem
from scheduler import SignalCollector
from utils.rubric_v1 import RubricResult


class SchedulerIntegrationTest(unittest.IsolatedAsyncioTestCase):
    async def test_handle_message_writes_once_and_dedupes(self):
        root = Path(tempfile.mkdtemp())
        config = {
            "database": {"path": str(root / "news.db")},
            "output": {
                "json_file": True,
                "json_dir": str(root / "news"),
                "console": False,
                "database": True,
            },
            "logging": {"level": "INFO", "file": str(root / "test.log")},
            "filter": {"chinese_only": True, "chinese_threshold": 0.1},
            "dedup": {"enabled": True},
            "sources": {},
        }
        config_path = root / "config.yaml"
        config_path.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")

        collector = SignalCollector(config_path=str(config_path))
        await collector.init()
        item = NewsItem(
            id="sched-test-1",
            source="test",
            source_name="测试",
            title="某公司发布新产品并签订重大合同",
            content="某公司今日发布新产品，并与客户签订重大合同，金额较大。",
            publish_time=time.time(),
        )
        await collector.handle_message(item)
        await collector.handle_message(
            NewsItem(**{**item.__dict__, "id": "sched-test-1"})
        )

        self.assertEqual(collector.stats["total_stored"], 1)
        self.assertGreaterEqual(collector.stats["total_repeat"], 1)
        rows = await collector.db_storage.query_recent(hours=1, limit=10)
        self.assertEqual(len(rows), 1)
        json_files = list((root / "news").glob("news_*.jsonl"))
        self.assertEqual(len(json_files), 1)
        self.assertEqual(len(json_files[0].read_text(encoding="utf-8").splitlines()), 1)
        await collector.db_storage.close()

    async def test_semantic_only_runs_for_new_canonical_after_dedup(self):
        root = Path(tempfile.mkdtemp())
        config = {
            "database": {"path": str(root / "news.db")},
            "output": {
                "json_file": True,
                "json_dir": str(root / "news"),
                "console": False,
                "database": True,
            },
            "logging": {"level": "WARNING", "file": str(root / "test.log")},
            "filter": {"chinese_only": True, "chinese_threshold": 0.1},
            "dedup": {"enabled": True},
            "sources": {},
        }
        config_path = root / "config.yaml"
        config_path.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")

        class FakeSemantic:
            def __init__(self):
                self.calls = 0

            def classify(self, title, content, rule_level=None):
                self.calls += 1
                return RubricResult(rule_level, "语义校准", "fake", "high")

        collector = SignalCollector(config_path=str(config_path))
        await collector.init()
        fake = FakeSemantic()
        collector.rubric_semantic = fake
        item = NewsItem(
            id="sched-semantic-1",
            source="test",
            source_name="测试",
            title="某公司发布新产品并签订重大合同",
            content="某公司今日发布新产品，并与客户签订重大合同，金额较大。",
            publish_time=time.time(),
        )
        await collector.handle_message(item)
        await collector.handle_message(NewsItem(**{**item.__dict__, "id": "sched-semantic-1"}))
        self.assertEqual(fake.calls, 1)
        self.assertEqual(collector.stats["total_stored"], 1)
        self.assertGreaterEqual(collector.stats["total_repeat"], 1)
        await collector.db_storage.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
