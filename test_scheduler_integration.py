"""调度器 + SQLite + JSONL 的最小集成测试（W-rubric 主判定）。"""
import json
import tempfile
import time
import unittest
from pathlib import Path

import yaml

from models import NewsItem
from scheduler import SignalCollector


def _config(root: Path, **extra) -> Path:
    config = {
        "run_mode": "batch",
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
    config.update(extra)
    p = root / "config.yaml"
    p.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
    return p


class SchedulerIntegrationTest(unittest.IsolatedAsyncioTestCase):
    async def test_handle_message_writes_once_and_dedupes(self):
        root = Path(tempfile.mkdtemp())
        config_path = _config(root)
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

    async def test_batch_handle_defers_then_w_rubric_maps_and_persists(self):
        root = Path(tempfile.mkdtemp())
        config_path = _config(root, information_weight={"enabled": True})
        collector = SignalCollector(config_path=str(config_path))
        await collector.init()
        item_w3 = NewsItem(
            id="w3-item", source="test", source_name="测试",
            title="全国社保基金委托投资管理办法发布",
            content="全国社保基金委托投资管理办法发布，涉及千家万户养老资金。",
            publish_time=time.time(),
        )
        item_red = NewsItem(
            id="red-item", source="test", source_name="测试",
            title="某公司涉嫌财务造假被立案",
            content="某公司涉嫌财务造假被立案调查。",
            publish_time=time.time() + 1,
        )
        await collector.handle_message(item_w3)
        await collector.handle_message(item_red)
        # batch 模式：handle_message 只做占位，不跑旧 rubric
        self.assertEqual(item_w3.importance_band, "")
        self.assertIn("待信息权重", item_w3.importance_reason)
        self.assertEqual(len(collector.collected_items), 2)

        async def fake_weights(all_items=True):
            self.assertTrue(all_items)
            item_w3.info_weight, item_w3.info_weight_band, item_w3.info_weight_reason = 61.3, "W3", "fake W3"
            item_red.info_weight, item_red.info_weight_band, item_red.info_weight_reason = 12.0, "RED", "fake RED"
            return {"candidates": 2, "sent": 0, "matched": 2}

        collector._analyze_information_weight_shadow = fake_weights
        await collector._apply_information_weight_rubric()

        self.assertEqual(item_w3.importance, 4)
        self.assertEqual(item_w3.importance_band, "W3")
        self.assertIn("W-rubric W3", item_w3.importance_reason)
        self.assertEqual(item_red.importance, 0)
        self.assertEqual(item_red.importance_band, "RED")
        self.assertEqual(item_red.importance_label, "红旗")

        rows = {r["source_id"]: r for r in await collector.db_storage.query_recent(
            hours=1, limit=10, min_importance=0
        )}
        self.assertEqual(rows["w3-item"]["importance"], 4)
        self.assertEqual(rows["w3-item"]["importance_band"], "W3")
        self.assertEqual(rows["w3-item"]["info_weight_band"], "W3")
        self.assertEqual(rows["red-item"]["importance"], 0)
        self.assertEqual(rows["red-item"]["importance_band"], "RED")
        await collector.db_storage.close()

        jpath = next((root / "news").glob("news_*.jsonl"))
        recs = {x["id"]: x for x in (
            json.loads(line) for line in jpath.read_text(encoding="utf-8").splitlines()
        )}
        self.assertEqual(recs["w3-item"]["importance"], 4)
        self.assertEqual(recs["w3-item"]["importance_band"], "W3")
        self.assertEqual(recs["red-item"]["importance"], 0)
        self.assertEqual(recs["red-item"]["importance_band"], "RED")

    async def test_batch_w_failure_falls_back_to_legacy_rubric(self):
        root = Path(tempfile.mkdtemp())
        config_path = _config(root, information_weight={"enabled": True})
        collector = SignalCollector(config_path=str(config_path))
        await collector.init()
        item = NewsItem(
            id="fallback-item", source="test", source_name="测试",
            title="某公司发布新产品并签订重大合同",
            content="某公司今日发布新产品，并与客户签订重大合同。",
            publish_time=time.time(),
        )
        await collector.handle_message(item)

        async def no_results(all_items=True):
            return {}

        collector._analyze_information_weight_shadow = no_results
        await collector._apply_information_weight_rubric()
        self.assertEqual(item.importance_band, "LEGACY")
        self.assertGreaterEqual(item.importance, 1)
        self.assertLessEqual(item.importance, 5)
        self.assertIn("LEGACY fallback", item.importance_reason)
        await collector.db_storage.close()

    async def test_realtime_scores_w_before_store(self):
        root = Path(tempfile.mkdtemp())
        config_path = _config(root, run_mode="realtime",
                              information_weight={"enabled": True})
        collector = SignalCollector(config_path=str(config_path))
        await collector.init()
        item = NewsItem(
            id="rt-item", source="test", source_name="测试",
            title="某公司签订重大合同", content="某公司今日签订重大合同。",
            publish_time=time.time(),
        )

        async def fake(all_items=True, items=None, quiet=False):
            for it in items:
                it.info_weight, it.info_weight_band = 61.3, "W3"
                it.info_weight_reason = "fake realtime"
            return {"candidates": 1, "sent": 0, "matched": 1}

        collector._analyze_information_weight_shadow = fake
        await collector.handle_message(item)
        self.assertEqual(item.importance, 4)
        self.assertEqual(item.importance_band, "W3")
        rows = await collector.db_storage.query_recent(hours=1, limit=10, min_importance=0)
        self.assertEqual(rows[0]["importance"], 4)
        self.assertEqual(rows[0]["importance_band"], "W3")
        await collector.db_storage.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
