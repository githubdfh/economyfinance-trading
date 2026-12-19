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


class QuotaFakeLLM(FakeLLM):
    """First batch succeeds, second raises quota exhaustion; later batches must not run."""

    def __init__(self, fail_on_call=2):
        super().__init__()
        self.fail_on_call = fail_on_call

    def chat(self, prompt, system=""):
        self.calls += 1
        if self.calls >= self.fail_on_call:
            raise RuntimeError(
                "Error code: 429 - Allocated quota exceeded, please increase your quota limit."
            )
        payload = json.loads(prompt)
        self.usage["calls"] += 1
        return json.dumps({"results": [
            {"i": x["i"], "has_new_fact": True, "micro_anchor": True,
             "red_flag": False, "P": 3, "M": 2, "I": 2, "F": 2, "D": 2,
             "E": 3, "K": 2, "why": "fake"}
            for x in payload
        ]}, ensure_ascii=False)


class TimeoutFakeLLM(FakeLLM):
    def chat(self, prompt, system=""):
        self.calls += 1
        raise TimeoutError("Request timed out.")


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
            self.assertEqual(items[0].info_weight_band, "W3")
            self.assertAlmostEqual(items[0].info_weight, 57.5, places=1)
            self.assertEqual(items[1].info_weight_band, "W3")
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

    async def test_second_run_hits_cache_and_does_not_call_llm_again(self):
        with tempfile.TemporaryDirectory() as d:
            cli = FakeLLM()
            items = [_item(1, 4), _item(2, 4)]
            first = InformationWeightShadow(cli, {"results_dir": d})
            s1 = await first.analyze_items(items)
            self.assertEqual(s1["sent"], 2)
            self.assertEqual(cli.calls, 1)

            # 新 run 新建 analyzer（模拟 scheduler 下一次运行）应读回缓存
            second = InformationWeightShadow(cli, {"results_dir": d})
            s2 = await second.analyze_items(items)
            self.assertEqual(s2["cache_hits"], 2)
            self.assertEqual(s2["sent"], 0)
            self.assertEqual(cli.calls, 1)
            # 缓存命中也要把 W 挂回 NewsItem（W-rubric 依赖它映射 importance）
            cached_items = [_item(1, 4), _item(2, 4)]
            s3 = await second.analyze_items(cached_items)
            self.assertEqual(s3["sent"], 0)
            self.assertEqual(cached_items[0].info_weight_band, "W3")
            self.assertAlmostEqual(cached_items[0].info_weight, 57.5, places=1)
            rows = Path(s1["report_file"]).read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(rows), 2)

    async def test_quota_error_aborts_remaining_batches_and_keeps_partial_results(self):
        with tempfile.TemporaryDirectory() as d:
            cli = QuotaFakeLLM(fail_on_call=2)
            items = [_item(i, 4) for i in range(1, 11)]
            a = InformationWeightShadow(
                cli, {"results_dir": d, "batch_size": 5, "concurrency": 1}
            )
            stats = await a.analyze_items(items, all_items=True)
            self.assertTrue(stats["aborted"])
            self.assertEqual(stats["aborted_reason"], "quota")
            self.assertEqual(stats["batches"], 2)
            self.assertEqual(stats["attempted_batches"], 2)
            self.assertEqual(cli.calls, 2)  # 首批成功、第二批 429 后不再发起其余批次
            self.assertEqual(stats["matched"], 5)
            self.assertEqual(items[0].info_weight_band, "W3")
            self.assertEqual(items[5].info_weight_band, "")
            rows = Path(stats["report_file"]).read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(rows), 5)  # 已成功批次的 W 不因后续 429 丢失

    async def test_timeout_aborts_immediately_instead_of_waiting_all_batches(self):
        with tempfile.TemporaryDirectory() as d:
            cli = TimeoutFakeLLM()
            items = [_item(i, 4) for i in range(1, 21)]
            a = InformationWeightShadow(
                cli, {"results_dir": d, "batch_size": 5, "concurrency": 1}
            )
            stats = await a.analyze_items(items, all_items=True)
            self.assertTrue(stats["aborted"])
            self.assertEqual(stats["aborted_reason"], "transport")
            self.assertEqual(stats["batches"], 4)
            self.assertEqual(stats["attempted_batches"], 1)
            self.assertEqual(cli.calls, 1)
            self.assertEqual(stats["matched"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
