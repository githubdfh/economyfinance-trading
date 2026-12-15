"""信息权重 W 与 importance 数据/存储/报表的对接测试。"""
import json
import tempfile
import time
import unittest
from pathlib import Path

from openpyxl import load_workbook

from models import NewsItem
from storage.json_storage import JsonFileStorage
from storage.sqlite_storage import SQLiteStorage
from utils.excel_exporter import _write_raw_excel, export_to_excel


def _item(**kw):
    base = dict(id="w1", source="src", source_name="测试源", title="测试标题",
                content="测试内容", publish_time=time.time(), importance=4)
    base.update(kw)
    return NewsItem(**base)


class TestInformationWeightIntegration(unittest.IsolatedAsyncioTestCase):
    def test_news_item_fields_roundtrip(self):
        item = _item(info_weight=61.3, info_weight_band="W3", info_weight_reason="测试",
                     importance_band="W3")
        d = item.to_dict()
        self.assertEqual(d["info_weight"], 61.3)
        self.assertEqual(d["info_weight_band"], "W3")
        self.assertEqual(d["info_weight_reason"], "测试")
        self.assertEqual(d["importance_band"], "W3")

    async def test_sqlite_w_update(self):
        with tempfile.TemporaryDirectory() as d:
            storage = SQLiteStorage(str(Path(d) / "news.db"))
            await storage.init_db()
            try:
                item = _item()
                self.assertTrue(await storage.save(item))
                rows = await storage.query_recent(hours=1, min_importance=0)
                self.assertEqual(rows[0]["info_weight_band"], "")
                item.info_weight = 61.3
                item.info_weight_band = "W3"
                item.info_weight_reason = "测试理由"
                item.importance_band = "W3"
                self.assertGreater(await storage.update_information_weights([item]), 0)
                rows = await storage.query_recent(hours=1, min_importance=0)
                self.assertAlmostEqual(rows[0]["info_weight"], 61.3, places=3)
                self.assertEqual(rows[0]["info_weight_band"], "W3")
                self.assertEqual(rows[0]["importance_band"], "W3")
                self.assertEqual(rows[0]["importance"], 4)  # importance 数值未变
            finally:
                await storage.close()

    async def test_json_w_update(self):
        with tempfile.TemporaryDirectory() as d:
            storage = JsonFileStorage(output_dir=d)
            item = _item()
            self.assertTrue(await storage.save(item))
            item.info_weight = 38.8
            item.info_weight_band = "W2"
            item.info_weight_reason = "json理由"
            item.importance_band = "W2"
            storage.update_items_batch([item])
            rows = []
            for f in Path(d).glob("news_*.jsonl"):
                rows += [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
            self.assertEqual(rows[-1]["info_weight_band"], "W2")
            self.assertAlmostEqual(rows[-1]["info_weight"], 38.8, places=2)
            self.assertEqual(rows[-1]["importance_band"], "W2")

    def test_excel_raw_includes_w_only_when_present(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "raw_w.xlsx"
            _write_raw_excel([_item(info_weight=65, info_weight_band="W3")], p)
            wb = load_workbook(p, read_only=True)
            headers = [c.value for c in wb.active[1]]
            self.assertIn("信息权重", headers)
            self.assertEqual(headers[headers.index("信息权重") + 1], "利好")
            wb.close()

            p2 = Path(d) / "raw_no_w.xlsx"
            _write_raw_excel([_item()], p2)
            wb = load_workbook(p2, read_only=True)
            self.assertNotIn("信息权重", [c.value for c in wb.active[1]])
            wb.close()

    def test_processed_excel_includes_w_column(self):
        with tempfile.TemporaryDirectory() as d:
            item = _item(info_weight=61.3, info_weight_band="W3",
                         related_stocks=["000001"],
                         benefit_stocks=[{"code": "000001", "name": "测试股", "score": 5}])
            path = export_to_excel(
                [item], output_path=d, filename="processed.xlsx", min_star=4,
                filter_cfg={"exclude_finance": False, "large_cap_threshold": 0},
            )
            wb = load_workbook(path, read_only=True)
            rows = list(wb.active.iter_rows(values_only=True))
            headers = list(rows[0])
            self.assertIn("信息权重", headers)
            wcol = headers.index("信息权重")
            self.assertIn("W3", str(rows[1][wcol]))
            wb.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
