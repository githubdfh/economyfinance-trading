"""去重倒排索引的等价性测试：结果必须和逐个扫描完全一致。"""
import time
import unittest

from models import NewsItem
from utils.dedup import (
    DedupEngine,
    _bigrams,
    _content_prefix,
    _jaccard,
    extract_numbers,
    normalize_text,
    numbers_compatible,
)


def brute_find(engine, item, norm_title):
    """改动前的逐个扫描实现，只用于对照。"""
    if len(norm_title) < 6:
        return None
    ts = item.publish_time or item.fetch_time or time.time()
    title_bigrams = _bigrams(norm_title)
    content_bigrams = _bigrams(
        normalize_text(_content_prefix(item.content or item.title))
    )
    numbers = extract_numbers(item.title)
    for rec in reversed(engine._recent):
        if abs(rec.ts - ts) > engine.window:
            continue
        la, lb = len(norm_title), len(rec.norm_title)
        if abs(la - lb) > max(6, int(0.5 * max(la, lb))):
            continue
        if not numbers_compatible(numbers, rec.numbers):
            continue
        tj = _jaccard(title_bigrams, rec.title_bigrams)
        if tj < 0.30:
            continue
        if tj >= engine.title_threshold:
            return rec
        cj = _jaccard(content_bigrams, rec.content_bigrams)
        if tj >= 0.60 and cj >= engine.content_threshold:
            return rec
        if cj >= 0.95 and tj >= 0.30:
            return rec
    return None


class DedupIndexTest(unittest.TestCase):
    def test_index_matches_brute_force(self):
        engine = DedupEngine()
        now = time.time()
        titles = [
            "某公司发布新产品并签订重大合同",
            "某公司今日发布新产品，并与客户签订重大合同，金额较大。",
            "美联储宣布利率决定维持不变",
            "上海本轮入冬失败，气象部门预计下周入冬概率较大",
            "央行开展逆回购操作 市场流动性保持合理充裕",
            "新能源汽车销量创新高 产业链公司业绩可期",
        ]
        for i, title in enumerate(titles):
            engine.check(NewsItem(
                id=f"seed{i}", source="s", source_name="s", title=title,
                content=title, publish_time=now - i * 60,
            ))

        probes = [
            "某公司发布新产品并签订重大合同",
            "某公司发布新产品签订重大合同 金额较大",
            "美联储宣布利率决定维持不变",
            "新能源汽车销量创新高，产业链公司业绩可期",
            "央行开展逆回购操作，市场流动性保持合理充裕",
            "完全无关的一条测试标题 用于确认不误判",
        ]
        for i, title in enumerate(probes):
            item = NewsItem(
                id=f"probe{i}", source="s2", source_name="s2", title=title,
                content=title, publish_time=now,
            )
            norm_title = normalize_text(title)
            indexed = engine._find_similar(item, norm_title)
            brute = brute_find(engine, item, norm_title)
            self.assertIs(indexed, brute, title)


if __name__ == "__main__":
    unittest.main(verbosity=2)
