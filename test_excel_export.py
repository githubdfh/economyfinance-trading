"""Excel 导出测试：未处理与处理后双输出。"""
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
import json

from openpyxl import load_workbook

from models import NewsItem
from utils.excel_exporter import _filter_benefit_stocks, _safe_save_workbook, export_to_excel
from utils.jsonl_to_excel import convert_jsonl_files


class ExcelExportTest(unittest.TestCase):
    def test_raw_and_processed_outputs(self):
        items = [
            NewsItem(
                id="1", source="x", source_name="x", title="资讯1",
                publish_time=datetime.now().timestamp(),
                benefit_stocks=[{"code": "600519", "name": "贵州茅台", "reason": "测试", "score": 5}],
            ),
            NewsItem(
                id="2", source="x", source_name="x", title="资讯2（无利好）",
                publish_time=datetime.now().timestamp(),
            ),
        ]
        out = Path(tempfile.mkdtemp())
        raw_dir = out / "raw"
        processed_dir = out / "processed"
        export_to_excel(
            items, output_path=str(processed_dir), filename="processed.xlsx",
            min_star=4, raw_filename="raw.xlsx", raw_output_path=str(raw_dir),
        )
        raw = raw_dir / "raw.xlsx"
        self.assertTrue(raw.exists())
        wb = load_workbook(raw, read_only=True)
        self.assertEqual(wb.active.max_row, 3)  # 表头 + 2 条
        self.assertEqual(wb.active.title, "LLM原始结果")
        self.assertEqual(
            [c.value for c in wb.active[1]],
            ["发布时间", "来源", "标题", "内容", "重要性", "利好", "URL"],
        )
        wb.close()

    def test_read_export_has_no_channel_column(self):
        root = Path(tempfile.mkdtemp())
        (root / "news_20261207.jsonl").write_text(
            json.dumps({
                "source": "x", "source_name": "x", "title": "测试",
                "content": "内容", "publish_time": datetime.now().timestamp(),
                "importance": 3, "channel": "快讯", "url": "https://example.com",
            }, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        out = root / "out"
        result = convert_jsonl_files(
            str(root), str(out), only_latest=False,
            include_importance=True, dates=["20261207"],
            filename_suffix="_incomplete",
        )
        self.assertEqual(result["total_records"], 1)
        wb = load_workbook(out / "news_20261207_incomplete.xlsx", read_only=True)
        headers = [c.value for c in wb.active[1]]
        self.assertNotIn("频道", headers)
        self.assertEqual(headers, ["发布时间", "来源", "标题", "内容", "重要性", "URL"])
        wb.close()

    def test_price_change_filter_is_removed(self):
        kept, _, _, _ = _filter_benefit_stocks(
            [{"code": "600547", "name": "山东黄金", "score": 5}], min_star=4
        )
        self.assertEqual([b["code"] for b in kept], ["600547"])

    def test_filter_counts_unlisted_and_non_main_separately(self):
        from unittest.mock import patch

        with patch("utils.excel_exporter._get_stock_info",
                   side_effect=lambda c: None if c == "999999" else {"name": c}), \
             patch("utils.excel_exporter.get_stock_board",
                   side_effect=lambda c: "main" if c == "600519" else "gem"):
            kept, unlisted, non_main, _ = _filter_benefit_stocks([
                {"code": "600519", "name": "贵州茅台", "score": 5},
                {"code": "300750", "name": "宁德时代", "score": 4},
                {"code": "999999", "name": "不存在", "score": 3},
            ], min_star=4)
        self.assertEqual([b["code"] for b in kept], ["600519"])
        self.assertEqual(unlisted, 1)
        self.assertEqual(non_main, 1)

    def test_finance_and_large_cap_can_be_disabled(self):
        items = [
            NewsItem(
                id="1", source="x", source_name="x", title="券商资讯",
                publish_time=datetime.now().timestamp(),
                related_stocks=["600030"],
                benefit_stocks=[{"code": "600030", "name": "中信证券", "reason": "测试", "score": 5}],
            ),
        ]
        out = Path(tempfile.mkdtemp())
        stats = {}
        path = export_to_excel(
            items, output_path=str(out / "processed"), filename="x.xlsx",
            raw_filename="raw.xlsx", raw_output_path=str(out / "raw"), stats_out=stats,
            filter_cfg={"exclude_finance": False, "large_cap_threshold": 0,
                        "log_filtered_companies": False},
        )
        self.assertTrue(path)
        self.assertEqual(stats["removed_finance"], 0)
        self.assertEqual(stats["removed_large_cap"], 0)

    def test_llm_style_matches_incomplete(self):
        items = [
            NewsItem(
                id="1", source="x", source_name="x", title="测试",
                publish_time=datetime.now().timestamp(), importance=5,
                related_stocks=["600000"],
                benefit_stocks=[{"code": "600000", "name": "浦发银行", "reason": "测试", "score": 5}],
            ),
        ]
        out = Path(tempfile.mkdtemp())
        export_to_excel(
            items, output_path=str(out / "processed"), filename="p.xlsx",
            raw_filename="r.xlsx", raw_output_path=str(out / "raw"),
            filter_cfg={"exclude_finance": False, "large_cap_threshold": 0,
                        "log_filtered_companies": False},
        )
        for path in (out / "raw" / "r.xlsx", out / "processed" / "p.xlsx"):
            wb = load_workbook(path, read_only=False)
            ws = wb.active
            self.assertEqual(ws.cell(1, 1).fill.start_color.rgb, "004472C4")
            self.assertEqual(ws.cell(1, 1).font.name, "微软雅黑")
            self.assertEqual(ws.cell(2, 5).fill.start_color.rgb, "00FFC7CE")
            wb.close()

    def test_locked_report_falls_back_to_locked_name(self):
        from openpyxl import Workbook
        from unittest.mock import patch

        out = Path(tempfile.mkdtemp())
        target = out / "news_test.xlsx"
        wb = Workbook()
        real_replace = os.replace
        calls = {"n": 0}

        def flaky_replace(src, dst):
            calls["n"] += 1
            if calls["n"] <= 6:
                raise PermissionError("locked")
            return real_replace(src, dst)

        with patch("utils.excel_exporter.os.replace", side_effect=flaky_replace):
            saved = _safe_save_workbook(wb, target)
        self.assertIn("_locked_", saved)

    def test_smaller_report_does_not_overwrite_larger(self):
        from openpyxl import Workbook

        out = Path(tempfile.mkdtemp())
        target = out / "news.xlsx"
        big = Workbook()
        for i in range(10):
            big.active.append([i])
        _safe_save_workbook(big, target)
        small = Workbook()
        small.active.append(["only"])
        saved = _safe_save_workbook(small, target, protect_shrink=True)
        self.assertIn("_partial_", saved)
        old = load_workbook(target, read_only=True)
        self.assertEqual(old.active.max_row, 10)
        old.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
