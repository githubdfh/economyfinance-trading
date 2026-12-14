"""财经分析 prompt 与受益标的清洗测试（无网络、无 LLM 调用）。"""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from models import NewsItem
from utils.benefit_analyzer import BenefitAnalyzer
from utils.llm_client import LLMClient, resolve_api_key


class _FakeLLM:
    pass


class BenefitAnalyzerTest(unittest.TestCase):
    def test_loads_finance_prompt(self):
        analyzer = BenefitAnalyzer(_FakeLLM(), {"prompt_file": "prompts/finance_news_analyst.md"})
        self.assertIn("A 股政策", analyzer.system_prompt)
        self.assertIn("严格 JSON", analyzer.system_prompt)

    def test_normalizes_and_rejects_invalid(self):
        raw = [
            {"code": "600000", "name": "浦发银行", "reason": "直接受益", "score": 5},
            {"code": "600000", "name": "重复", "reason": "重复", "score": 4},
            {"code": "12345", "name": "错误代码", "reason": "x", "score": 3},
            {"code": "000001", "name": "平安银行", "reason": "x", "score": 9},
            {"code": "300750", "name": "宁德时代", "reason": "直接受益", "score": 4},
        ]
        out = BenefitAnalyzer._normalize_benefits(raw)
        self.assertEqual([x["code"] for x in out], ["600000", "300750"])

    def test_resolve_api_key_priority(self):
        with patch.dict("os.environ", {"DASHSCOPE_API_KEY": "dash", "LLM_API_KEY": "llm"}, clear=True):
            self.assertEqual(resolve_api_key({}), "llm")
            self.assertEqual(resolve_api_key({"api_key": "cfg"}), "cfg")

    def test_token_plan_key_resolution(self):
        with patch.dict("os.environ", {"QWEN_TOKEN_PLAN_API_KEY": "tp"}, clear=True):
            key = resolve_api_key({
                "provider": "openai",
                "base_url": "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
            })
            self.assertEqual(key, "tp")

    def test_token_plan_prefers_plan_key_over_dashscope(self):
        from utils.llm_client import resolve_api_key_with_source

        with patch.dict(
            "os.environ",
            {"QWEN_TOKEN_PLAN_API_KEY": "tp", "DASHSCOPE_API_KEY": "ds"},
            clear=True,
        ):
            key, source = resolve_api_key_with_source({
                "provider": "openai",
                "base_url": "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
            })
            self.assertEqual(key, "tp")
            self.assertEqual(source, "QWEN_TOKEN_PLAN_API_KEY")

    def test_qwen_extra_body(self):
        client = LLMClient(
            api_key="x",
            provider="openai",
            model="qwen4-35b-a3b",
            extra_body={"enable_thinking": False},
        )
        self.assertFalse(client.extra_body["enable_thinking"])

    def test_llm_usage_and_cost(self):
        client = LLMClient(
            api_key="x", provider="openai", model="m",
            pricing={"input_price_per_m": 2, "output_price_per_m": 4},
        )
        client._record_usage(1_000_000, 500_000)
        usage = client.usage_summary()
        self.assertEqual(usage["total_tokens"], 1_500_000)
        self.assertEqual(usage["estimated_cost"], 4.0)

    def test_unlimited_and_adaptive_content(self):
        class FakeLLM:
            def chat_json(self, *args, **kwargs):
                return []

        analyzer = BenefitAnalyzer(FakeLLM(), {
            "max_analyze": 0,
            "min_importance": 1,
            "content_chars": {"high": 80, "normal": 40, "low": 20},
        })
        item = NewsItem(
            id="1", source="x", source_name="x", title="标题",
            content="甲" * 200, importance=5,
        )
        text = analyzer._build_news_text([item])
        self.assertIn("……", text)
        self.assertIn("|5|", text)
        self.assertEqual(analyzer.max_analyze, 0)

    def test_batch_dedup_keeps_highest_priority(self):
        from utils.benefit_analyzer import BenefitAnalyzer

        analyzer = BenefitAnalyzer.__new__(BenefitAnalyzer)
        analyzer.dedup_enabled = True
        analyzer.dedup_dry_run = False
        analyzer.dedup_min_repeat = 2
        analyzer.dedup_max_keep = 1
        analyzer.dedup_single = False
        analyzer.dedup_removed = 0
        analyzer._cache = {}
        analyzer.cache_key = "test"
        analyzer.results_dir = ""
        analyzer.llm = _FakeLLM()
        benefits = [
            {"code": "300496", "name": "中科创达", "reason": "x", "score": 4},
            {"code": "688111", "name": "金山办公", "reason": "x", "score": 4},
        ]
        low = NewsItem(id="low", source="x", source_name="x", title="低",
                       importance=2, publish_time=1)
        high = NewsItem(id="high", source="x", source_name="x", title="高",
                        importance=4, publish_time=2)
        out = analyzer._dedup_batch([
            (low, "h1", benefits),
            (high, "h2", [dict(b) for b in benefits]),
        ])
        self.assertTrue(any(x[0] is high and x[2] for x in out))
        self.assertTrue(any(x[0] is low and not x[2] for x in out))
        self.assertEqual(analyzer.dedup_removed, 1)

    def test_high_importance_does_not_exempt_whole_group(self):
        analyzer = BenefitAnalyzer.__new__(BenefitAnalyzer)
        analyzer.dedup_enabled = True
        analyzer.dedup_dry_run = False
        analyzer.dedup_min_repeat = 2
        analyzer.dedup_max_keep = 1
        analyzer.dedup_single = False
        analyzer.dedup_removed = 0
        analyzer._cache = {}
        analyzer.cache_key = "test"
        analyzer.results_dir = ""
        analyzer.llm = _FakeLLM()
        benefits = [
            {"code": "688008", "name": "a", "reason": "x", "score": 5},
            {"code": "688041", "name": "b", "reason": "x", "score": 5},
        ]
        first = NewsItem(id="1", source="x", source_name="x", title="a", importance=5)
        second = NewsItem(id="2", source="x", source_name="x", title="b", importance=5)
        out = analyzer._dedup_batch([
            (first, "h1", [dict(b) for b in benefits]),
            (second, "h2", [dict(b) for b in benefits]),
        ])
        self.assertEqual(sum(1 for x in out if x[2]), 1)
        self.assertEqual(analyzer.dedup_removed, 1)

    def test_retry_missing_ids_and_persist(self):
        class RetryLLM:
            def __init__(self):
                self.calls = 0

            def chat_json(self, *args, **kwargs):
                self.calls += 1
                if self.calls == 1:
                    return [{"id": "1", "benefit_companies": []}]
                return [{"id": "2", "benefit_companies": []}]

        out = tempfile.mkdtemp()
        analyzer = BenefitAnalyzer(RetryLLM(), {
            "max_analyze": 0, "min_importance": 1,
            "batch_size": 2, "results_dir": out,
        })
        items = [
            NewsItem(id="1", source="x", source_name="x", title="a", content="a"),
            NewsItem(id="2", source="x", source_name="x", title="b", content="b"),
        ]
        results = asyncio.run(analyzer._analyze_with_retry(items))
        self.assertEqual({r["id"] for r in results}, {"1", "2"})
        self.assertTrue(list(Path(out).glob("llm_results_*.jsonl")))

    def test_salvage_truncated_json(self):
        text = (
            "```json\n"
            '[{"id": "1", "benefit_companies": []},'
            ' {"id": "2", "benefit_companies": []},'
            ' {"id": "3", "benefit_companies": ['
        )
        parsed = LLMClient._extract_json(text)
        self.assertEqual([x["id"] for x in parsed], ["1", "2"])

    def test_loads_id_cache_to_skip_llm(self):
        out = tempfile.mkdtemp()
        Path(out, "llm_results_20261209.jsonl").write_text(
            '{"id": "1", "benefit_companies": [{"code": "600000", "name": "浦发银行", "reason": "测试", "score": 4}]}\n',
            encoding="utf-8",
        )

        class FailLLM:
            def chat_json(self, *args, **kwargs):
                raise AssertionError("cache hit should not call LLM")

        analyzer = BenefitAnalyzer(FailLLM(), {
            "max_analyze": 0, "min_importance": 1, "results_dir": out,
            "allow_legacy_cache": True,
        })
        items = [NewsItem(id="1", source="x", source_name="x", title="a", content="a")]
        self.assertEqual(asyncio.run(analyzer.analyze_items(items)), 0)
        self.assertEqual(len(items[0].benefit_stocks), 1)

    def test_cache_key_mismatch_is_ignored(self):
        out = tempfile.mkdtemp()
        Path(out, "llm_results_20261209.jsonl").write_text(
            '{"id": "1", "cache_key": "old", "model": "qwen4-35b-a3b",'
            ' "benefit_companies": [{"code": "600000", "name": "浦发银行", "score": 4}]}\n',
            encoding="utf-8",
        )
        analyzer = BenefitAnalyzer(_FakeLLM(), {
            "results_dir": out, "allow_legacy_cache": False,
        })
        self.assertEqual(analyzer._id_cache, {})

    def test_retry_exception_keeps_first_results(self):
        class PartialThenError:
            def __init__(self):
                self.calls = 0

            def chat_json(self, *args, **kwargs):
                self.calls += 1
                if self.calls == 1:
                    return [{"id": "1", "benefit_companies": []}]
                raise RuntimeError("quota exhausted")

        analyzer = BenefitAnalyzer(PartialThenError(), {
            "batch_size": 2, "results_dir": tempfile.mkdtemp(),
        })
        items = [
            NewsItem(id="1", source="x", source_name="x", title="a"),
            NewsItem(id="2", source="x", source_name="x", title="b"),
        ]
        results = asyncio.run(analyzer._analyze_with_retry(items))
        self.assertEqual([r["id"] for r in results], ["1"])

    def test_dict_wrapped_results_are_normalized(self):
        class WrappedLLM:
            def chat_json(self, *args, **kwargs):
                return {"results": [{"id": "1", "benefit_companies": []}]}

        analyzer = BenefitAnalyzer(WrappedLLM(), {
            "results_dir": tempfile.mkdtemp(),
        })
        item = NewsItem(id="1", source="x", source_name="x", title="a")
        self.assertEqual(asyncio.run(analyzer.analyze_items([item])), 1)

    def test_cross_batch_dedup(self):
        class SameBenefitLLM:
            def chat_json(self, prompt, **kwargs):
                ids = []
                for line in prompt.splitlines():
                    if line.startswith("[") and "|" in line:
                        ids.append(line.split("] ", 1)[1].split("|")[0].strip())
                return [
                    {
                        "id": x,
                        "benefit_companies": [
                            {"code": "300496", "name": "中科创达", "reason": "x", "score": 4},
                            {"code": "688111", "name": "金山办公", "reason": "x", "score": 4},
                        ],
                    }
                    for x in ids
                ]

        analyzer = BenefitAnalyzer(SameBenefitLLM(), {
            "batch_size": 1,
            "results_dir": tempfile.mkdtemp(),
            "benefit_dedup": {"enabled": True, "min_repeat": 2, "max_keep": 1},
        })
        items = [
            NewsItem(id="1", source="x", source_name="x", title="a", importance=3),
            NewsItem(id="2", source="x", source_name="x", title="b", importance=3),
        ]
        asyncio.run(analyzer.analyze_items(items))
        self.assertEqual(sum(1 for x in items if x.benefit_stocks), 1)
        self.assertEqual(analyzer.dedup_removed, 1)

    def test_salvage_skips_bad_object(self):
        text = (
            '[{"id": "bad", "reason": "未转义"引号"},'
            '{"id": "good", "benefit_companies": []}]'
        )
        parsed = LLMClient._extract_json(text)
        self.assertEqual([x["id"] for x in parsed], ["good"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
