import json
import tempfile
import unittest
from pathlib import Path

from models import NewsItem
from utils.information_weight_shadow import InformationWeightShadow


class FakeLLM:
    model = "fake-model"

    def __init__(self):
        self.calls = 0
        self.usage = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0}

    def chat(self, prompt, system=""):
        self.calls += 1
        payload = json.loads(prompt)
        self.usage["calls"] += 1
        self.usage["prompt_tokens"] += 100
        self.usage["completion_tokens"] += 50
        return json.dumps({"results": [
            {"i": x["i"], "has_new_fact": True, "micro_anchor": True,
             "red_flag": False, "P": 3, "M": 2, "I": 2, "F": 2, "D": 2,
             "E": 3, "K": 2, "why": "fake"}
            for x in payload
        ]}, ensure_ascii=False)

    def usage_summary(self):
        return dict(self.usage)


def _item(i, importance=4):
    return NewsItem(id=str(i), source="src", source_name="测试", title=f"标题{i}",
                    content="行业新规改变成本。", importance=importance)


class TestInformationWeightShadow(unittest.IsolatedAsyncioTestCase):
    async def test_shadow_writes_report_without_touching_importance(self):
        with tempfile.TemporaryDirectory() as d:
            cli = FakeLLM()
            a = InformationWeightShadow(cli, {"results_dir": d, "max_items": 50})
            items = [_item(1, 4), _item(2, 3)]
            stats = await a.analyze_items(items)
            self.assertEqual(stats["sent"], 2)
            self.assertEqual(stats["matched"], 2)
            p = Path(stats["report_file"])
            self.assertTrue(p.exists())
            rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["weight"]["band"], "W3")
            self.assertEqual(items[0].importance, 4)
            self.assertEqual(items[1].importance, 3)
            self.assertEqual(items[0].benefit_stocks, [])
            self.assertEqual(rows[0]["scores"]["p"], 3)

    async def test_min_importance_and_max_items(self):
        with tempfile.TemporaryDirectory() as d:
            cli = FakeLLM()
            a = InformationWeightShadow(cli, {"results_dir": d, "min_importance": 3, "max_items": 1})
            stats = await a.analyze_items([_item(1, 2), _item(2, 4), _item(3, 5)])
            self.assertEqual(stats["eligible"], 2)
            self.assertEqual(stats["sent"], 1)
            self.assertEqual(stats["matched"], 1)

    async def test_empty_items_does_not_call_llm(self):
        with tempfile.TemporaryDirectory() as d:
            cli = FakeLLM()
            a = InformationWeightShadow(cli, {"results_dir": d})
            stats = await a.analyze_items([])
            self.assertEqual(stats["sent"], 0)
            self.assertEqual(cli.calls, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
