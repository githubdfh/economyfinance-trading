"""
文本去重工具 - 精确哈希 + 标题/正文近似匹配 + 多平台折叠支持

三层去重：
1. content_hash 精确匹配（同一源重复）
2. 归一化标题精确匹配（去掉"财联社11月23日电，"这类前缀后完全一致）
3. 近似匹配：字符二元组 Jaccard（标题 / 正文前200字）+ 数字一致性校验

近似匹配通过后，调用方可以把重复报道折叠到首次收录的那条上，
形成"多平台验证[M]"。
"""
from __future__ import annotations

import hashlib
import math
import re
import time
import unicodedata
from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, List, Optional, Set

from models import NewsItem
from utils.embeddings import cosine as _embed_cosine


# 各数据源常见的前缀：财联社11月23日电， / 金十数据11月23日讯， / 格隆汇11月23日丨 ...
_PREFIX_PATTERNS = [
    re.compile(p) for p in (
        r"^[\u4e00-\u9fa5A-Za-z]{2,10}\d{1,2}月\d{1,2}日(?:讯|电)[，,：:丨|]?",
        r"^[\u4e00-\u9fa5A-Za-z]{2,10}\d{1,2}月\d{1,2}日[，,：:丨|]",
        r"^【[^】]{0,20}】",
    )
]

# 标点、空白（全角半角都覆盖）
_PUNCT_RE = re.compile(
    r"[\s\u3000，。！？；：、“”‘’（）【】《》〈〉…—·\-—_,.!?:;\"'()\[\]{}<>\\/|~`@#$%^&*+=]+"
)

# 数字（支持小数）
_NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def normalize_text(text: str) -> str:
    """归一化：全角转半角、去来源/日期前缀、去标点空白。用于精确标题匹配。"""
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text)
    for pat in _PREFIX_PATTERNS:
        t = pat.sub("", t)
    t = _PUNCT_RE.sub("", t)
    return t


def _bigrams(text: str) -> frozenset:
    """字符二元组集合（中文短文本相似度比词袋更稳）"""
    if not text:
        return frozenset()
    if len(text) == 1:
        return frozenset([text])
    return frozenset(text[i:i + 2] for i in range(len(text) - 1))


_ASCII_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9\-]{2,}")


def _doc_gram_counts(text: str) -> dict:
    """整篇（标题+正文）的字符二元组计数，给 TF-IDF 余弦用。"""
    s = normalize_text(text)
    counts: dict = {}
    for i in range(len(s) - 1):
        g = s[i:i + 2]
        counts[g] = counts.get(g, 0) + 1
    return counts


def _ascii_tokens(text: str) -> frozenset:
    """英文/数字专有词（小写）：OpenAI、Skydive 这种事件指纹。"""
    return frozenset(
        m.group(0).lower() for m in _ASCII_TOKEN_RE.finditer(text or "")
        if len(m.group(0)) >= 4
    )


def _quads(text: str) -> frozenset:
    """归一化文本的 4-gram 集合（判断是否「同一份内容」的最强词面信号）。"""
    if len(text) < 4:
        return frozenset()
    return frozenset(text[i:i + 4] for i in range(len(text) - 3))


def _normalize_number(raw: str) -> str:
    """数字归一：去前导零、去小数末尾的 0（13.680 -> 13.68，80.0 -> 80）"""
    if "." in raw:
        raw = raw.rstrip("0").rstrip(".")
    raw = raw.lstrip("0")
    return raw or "0"


def extract_numbers(text: str) -> frozenset:
    """提取文本中的数字（先去掉千分位逗号），用于数字一致性校验"""
    if not text:
        return frozenset()
    t = unicodedata.normalize("NFKC", text).replace(",", "").replace("，", "")
    return frozenset(_normalize_number(n) for n in _NUM_RE.findall(t))


def numbers_compatible(a: frozenset, b: frozenset) -> bool:
    """
    数字一致性：两边的数字集合必须是包含关系（或完全相同）。

    目的：避免把同一模板、不同数据的两条报道合并，例如
      "昨日今晨重要新闻汇总（2026-11-23）" 与 "……（2026-11-22）"
      "PMI初值 48.7，前值49.6" 与 "PMI初值 51.2，前值48.7"
    也允许"一条信息更全"的情况：
      "指数跌破23000点，最新22985.09点" 与 "指数跌破23000点"
    """
    if not a or not b:
        return True
    return a <= b or b <= a


def _jaccard(a: frozenset, b: frozenset) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if not inter:
        return 0.0
    return inter / (len(a) + len(b) - inter)


def _content_prefix(text: str, limit: int = 200) -> str:
    return (text or "")[:limit]


@dataclass(eq=False)
class _Record:
    """已收录（canonical）报道的索引记录"""
    item: NewsItem
    key: Optional[tuple]
    norm_title: str
    title_bigrams: frozenset
    content_bigrams: frozenset
    numbers: frozenset
    ts: float
    order: int = 0
    doc_tf: dict = None
    doc_grams: frozenset = frozenset()
    tokens: frozenset = frozenset()
    title_tokens: frozenset = frozenset()
    doc_norm: str = ""
    embedding: object = None


class DedupEngine:
    """
    轻量级去重/折叠引擎。

    - check(item) -> None：新报道，已登记
    - check(item) -> NewsItem：重复报道，返回首次收录的那条（调用方可折叠）
    """

    def __init__(
        self,
        max_size: int = 20000,
        window_hours: float = 48,
        title_threshold: float = 0.85,
        content_threshold: float = 0.80,
        fuzzy: bool = True,
        topic_threshold: float = 0.30,
        topic_title_threshold: float = 0.22,
        topic_same_source_threshold: float = 0.50,
        topic_quad_threshold: float = 0.15,
        topic_quad_cos: float = 0.45,
        embedder=None,
        topic_embedding_threshold: float = 0.82,
    ):
        self.max_size = max_size
        self.window = float(window_hours) * 3600
        self.title_threshold = title_threshold
        self.content_threshold = content_threshold
        self.fuzzy = fuzzy
        self.topic_threshold = topic_threshold
        self.topic_title_threshold = topic_title_threshold
        self.topic_same_source_threshold = topic_same_source_threshold
        self.topic_quad_threshold = topic_quad_threshold
        self.topic_quad_cos = topic_quad_cos
        self.embedder = embedder
        self.topic_embedding_threshold = topic_embedding_threshold

        self._recent: Deque[_Record] = deque()
        self._hash_map: Dict[str, _Record] = {}
        self._title_map: Dict[str, _Record] = {}
        self._key_map: Dict[tuple, _Record] = {}
        self._seen_keys: Set[tuple] = set()
        # 记录每个 canonical 注册过的别名，淘汰时一起回收
        self._alias_keys: Dict[int, List[tuple[str, str]]] = {}
        # 标题 bigram -> 记录集合 的倒排索引，供近似匹配先筛候选
        self._title_index: Dict[str, Set[_Record]] = {}
        self._seq = 0
        # 全文 TF-IDF（找「同一事件、不同措辞」的重复）：df 与英文词倒排
        self._df: Dict[str, int] = {}
        self._token_index: Dict[str, Set[_Record]] = {}
        self._doc_count = 0
        self.last_topic_cos = 0.0
        self.last_topic_esim = 0.0
        # 本次 check 的结果是否只是"已处理过的同一份稿"（轮询重复）
        self.last_repeat = False
        self.last_topic_cos = 0.0
        self.last_topic_esim = 0.0

    # ------------------------------------------------------------------ API
    def check(self, item: NewsItem) -> Optional[NewsItem]:
        """
        判断 item 是否重复。
        返回 None 表示新报道（并已登记到索引）；
        返回 NewsItem 表示与之前某条重复（该条即首次收录的 canonical）。

        若只是轮询中再次取到已经处理过的同一份稿，last_repeat 为 True，
        调用方应直接跳过（不重复折叠、不重复计数）。
        """
        self.last_repeat = False
        self.last_topic_cos = 0.0
        self.last_topic_esim = 0.0

        if not item.content_hash and (item.title or item.content):
            item.content_hash = item._calc_hash()

        key = (item.source, item.id) if item.id else None

        # 同一条（源 + ID）已处理过：轮询重复
        if key is not None and key in self._seen_keys:
            self.last_repeat = True
            rec = self._key_map.get(key)
            return rec.item if rec is not None else None

        norm_title = normalize_text(item.title) or normalize_text(item.content)

        # 第 1 层：内容哈希精确匹配
        rec = self._hash_map.get(item.content_hash) if item.content_hash else None
        # 第 2 层：归一化标题精确匹配
        if rec is None and norm_title:
            rec = self._title_map.get(norm_title)
        # 第 3 层：近似匹配
        if rec is None and self.fuzzy and norm_title:
            rec = self._find_similar(item, norm_title)
        # 第 4 层：同一事件、措辞完全不同的重复（罕见英文词 + TF-IDF 余弦）
        if rec is None and self.fuzzy and norm_title:
            rec = self._find_topic_similar(item)

        if rec is not None:
            self._mark_duplicate(item, norm_title, key, rec)
            return rec.item

        # 新报道：登记
        self._register(item, norm_title, key)
        return None

    def _mark_duplicate(self, item: NewsItem, norm_title: str, key, rec: _Record):
        """登记重复稿：源+ID 索引、哈希/标题别名（不新建 canonical）"""
        if key is not None:
            self._seen_keys.add(key)
            self._key_map.setdefault(key, rec)
        self._add_alias(item, norm_title, rec)
        toks = _ascii_tokens((item.title or "") + " " + (item.content or ""))
        if toks:
            rec.tokens = rec.tokens | toks
            for tok in toks:
                self._token_index.setdefault(tok, set()).add(rec)
        title_toks = _ascii_tokens(item.title or "")
        if title_toks:
            rec.title_tokens = rec.title_tokens | title_toks

    def _find_topic_similar(self, item: NewsItem) -> Optional[_Record]:
        """同一事件、措辞完全不同的重复：罕见英文词做候选 + 全文 TF-IDF 余弦。

        例：8 家媒体写 OpenAI 的 Skydive，标题 bigram Jaccard 只有 0.07~0.39，
        但正文共享大量低频二元组 → TF-IDF 余弦 0.25~0.94（无关的 OpenAI 新闻
        最高 0.19）。阈值 0.22 能把这一组收成一个 cluster、不误伤其它。
        """
        text = (item.title or "") + " " + (item.content or "")
        norm_text = normalize_text(text)
        tokens = _ascii_tokens(text)
        if not tokens:
            return None

        candidates: Set[_Record] = set()
        for tok in tokens:
            bucket = self._token_index.get(tok)
            if bucket and len(bucket) <= 12:
                candidates.update(bucket)
        if not candidates:
            return None

        n = self._doc_count or 1
        df = self._df
        counts = _doc_gram_counts(text)
        item_vec = {g: c * math.log((n + 1) / (df.get(g, 0) + 1)) for g, c in counts.items()}
        item_norm = math.sqrt(sum(v * v for v in item_vec.values()))
        if item_norm == 0:
            return None
        ts = item.publish_time or item.fetch_time or time.time()
        numbers = extract_numbers(item.title)
        title_tokens = _ascii_tokens(item.title or "")
        # 本地 embedding（可选）：词面规则过不了时，语义余弦兜底
        item_emb = None
        if self.embedder is not None and getattr(self.embedder, "available", False):
            try:
                item_emb = self.embedder.embed_one(text)
            except Exception:
                item_emb = None

        for rec in sorted(candidates, key=lambda r: r.order, reverse=True):
            if abs(rec.ts - ts) > self.window or not rec.doc_tf:
                continue
            if not numbers_compatible(numbers, rec.numbers):
                continue
            dot = 0.0
            rec_norm_sq = 0.0
            for g, c in rec.doc_tf.items():
                w = c * math.log((n + 1) / (df.get(g, 0) + 1))
                rec_norm_sq += w * w
                if g in item_vec:
                    dot += item_vec[g] * w
            if rec_norm_sq <= 0:
                continue
            cos = dot / (item_norm * math.sqrt(rec_norm_sq))
            if cos < self.topic_title_threshold:
                continue

            # 双阈值：余弦 >= topic_threshold 直接收；余弦落在
            # [topic_title_threshold, topic_threshold) 时，要求双方标题
            # 都含同一个罕见英文词（如 Skydive）才收 —— 短讯/改写标题的
            # 余弦天然偏低，但标题里顶着 event token，是强信号。
            title_hit = bool(title_tokens & rec.title_tokens)
            threshold = (
                self.topic_title_threshold if title_hit else self.topic_threshold
            )
            lex_ok = cos >= threshold

            # 防「同话题不同事件」的两道闸门（LLM 标注回测得出）：
            # 1) 同源的多是同一栏目的不同期/不同更新，要求更高余弦；
            # 2) 4-gram 重叠太低 → 只是共享几个词，不是同一份内容。
            if lex_ok:
                same_src = rec.item.source == item.source
                if same_src and cos < self.topic_same_source_threshold:
                    lex_ok = False
            if lex_ok and cos < self.topic_quad_cos:
                q_item = _quads(norm_text)
                q_rec = _quads(rec.doc_norm)
                if q_item and q_rec:
                    g4 = len(q_item & q_rec) / min(len(q_item), len(q_rec))
                    if g4 < self.topic_quad_threshold:
                        lex_ok = False

            if lex_ok:
                self.last_topic_cos = cos
                return rec

            # 语义兜底：词面规则没过，但 embedding 余弦够高 → 同一事件
            if item_emb is not None and self.embedder is not None:
                rec_emb = rec.embedding
                if rec_emb is None:
                    try:
                        rec_emb = self.embedder.embed_one(rec.doc_norm or "")
                    except Exception:
                        rec_emb = None
                    rec.embedding = rec_emb
                if rec_emb is not None:
                    esim = _embed_cosine(item_emb, rec_emb)
                    if esim is not None and esim >= self.topic_embedding_threshold:
                        self.last_topic_cos = cos
                        self.last_topic_esim = esim
                        return rec
        return None

    def _find_similar(self, item: NewsItem, norm_title: str) -> Optional[_Record]:
        if len(norm_title) < 6:
            return None

        ts = item.publish_time or item.fetch_time or time.time()
        title_bigrams = _bigrams(norm_title)
        content_bigrams = _bigrams(
            normalize_text(_content_prefix(item.content or item.title))
        )
        numbers = extract_numbers(item.title)

        # 倒排索引：tj = |A∩B|/|A∪B| >= 0.30 意味着 |A∩B| >= 0.30*|A|，
        # 只有共享这么多 bigram 的记录才可能命中。先用索引筛候选，再按
        # 原顺序（最近 -> 最早）做完整判定，命中结果与逐个扫描完全一致。
        need = max(1, math.ceil(0.30 * len(title_bigrams)))
        shared: Dict[_Record, int] = {}
        for gram in title_bigrams:
            for rec in self._title_index.get(gram, ()):
                shared[rec] = shared.get(rec, 0) + 1
        candidates = [rec for rec, count in shared.items() if count >= need]
        candidates.sort(key=lambda rec: rec.order, reverse=True)

        for rec in candidates:
            if abs(rec.ts - ts) > self.window:
                continue

            # 长度预筛：同一报道改写的标题长度接近
            la, lb = len(norm_title), len(rec.norm_title)
            if abs(la - lb) > max(6, int(0.5 * max(la, lb))):
                continue

            # 数字不一致直接排除（防止模板化标题误合并）
            if not numbers_compatible(numbers, rec.numbers):
                continue

            tj = _jaccard(title_bigrams, rec.title_bigrams)
            if tj < 0.30:
                continue

            # 规则 1：标题高度相似
            if tj >= self.title_threshold:
                return rec

            # 规则 2：标题中等相似 + 正文高度相似
            cj = _jaccard(content_bigrams, rec.content_bigrams)
            if tj >= 0.60 and cj >= self.content_threshold:
                return rec

            # 规则 3：正文几乎逐字相同（同稿转载），标题只要有一定重合
            if cj >= 0.95 and tj >= 0.30:
                return rec

        return None

    # ------------------------------------------------------------ internals
    def _register(self, item: NewsItem, norm_title: str, key=None):
        ts = item.publish_time or item.fetch_time or time.time()
        rec = _Record(
            item=item,
            key=key,
            norm_title=norm_title,
            title_bigrams=_bigrams(norm_title),
            content_bigrams=_bigrams(
                normalize_text(_content_prefix(item.content or item.title))
            ),
            numbers=extract_numbers(item.title),
            ts=ts,
        )

        self._recent.append(rec)
        self._seq += 1
        rec.order = self._seq
        text = (item.title or "") + " " + (item.content or "")
        counts = _doc_gram_counts(text)
        rec.doc_tf = counts
        rec.doc_grams = frozenset(counts)
        rec.tokens = _ascii_tokens(text)
        rec.title_tokens = _ascii_tokens(item.title or "")
        rec.doc_norm = normalize_text(text)
        for g in rec.doc_grams:
            self._df[g] = self._df.get(g, 0) + 1
        for tok in rec.tokens:
            self._token_index.setdefault(tok, set()).add(rec)
        self._doc_count += 1
        for gram in rec.title_bigrams:
            self._title_index.setdefault(gram, set()).add(rec)
        if item.content_hash:
            self._hash_map[item.content_hash] = rec
        if norm_title:
            self._title_map[norm_title] = rec
        if key is not None:
            self._seen_keys.add(key)
            self._key_map[key] = rec

        # 数量上限 + 时间窗口：清理最旧的，避免长期运行时内存膨胀
        horizon = ts - 3 * self.window
        while self._recent and (
            len(self._recent) > self.max_size or self._recent[0].ts < horizon
        ):
            old = self._recent.popleft()
            if old.key is not None:
                self._seen_keys.discard(old.key)
                if self._key_map.get(old.key) is old:
                    self._key_map.pop(old.key, None)
            if self._hash_map.get(old.item.content_hash) is old:
                self._hash_map.pop(old.item.content_hash, None)
            if old.norm_title and self._title_map.get(old.norm_title) is old:
                self._title_map.pop(old.norm_title, None)
            for kind, key in self._alias_keys.pop(id(old), []):
                mapping = self._hash_map if kind == "hash" else self._title_map
                if mapping.get(key) is old:
                    mapping.pop(key, None)
            for gram in old.title_bigrams:
                bucket = self._title_index.get(gram)
                if bucket is not None:
                    bucket.discard(old)
                    if not bucket:
                        self._title_index.pop(gram, None)
            for g in old.doc_grams:
                c = self._df.get(g, 0) - 1
                if c > 0:
                    self._df[g] = c
                else:
                    self._df.pop(g, None)
            for tok in old.tokens:
                bucket = self._token_index.get(tok)
                if bucket is not None:
                    bucket.discard(old)
                    if not bucket:
                        self._token_index.pop(tok, None)
            self._doc_count = max(0, self._doc_count - 1)

    def _add_alias(self, item: NewsItem, norm_title: str, rec: _Record):
        """记录重复项的哈希/标题别名，后续同稿可直达 canonical"""
        if item.content_hash:
            self._hash_map.setdefault(item.content_hash, rec)
            if self._hash_map.get(item.content_hash) is rec:
                key = ("hash", item.content_hash)
                if key not in self._alias_keys.setdefault(id(rec), []):
                    self._alias_keys[id(rec)].append(key)
        if norm_title:
            self._title_map.setdefault(norm_title, rec)
            if self._title_map.get(norm_title) is rec:
                key = ("title", norm_title)
                if key not in self._alias_keys.setdefault(id(rec), []):
                    self._alias_keys[id(rec)].append(key)

    # ------------------------------------------------------------- utilities
    def clear(self):
        self._recent.clear()
        self._hash_map.clear()
        self._title_map.clear()
        self._key_map.clear()
        self._seen_keys.clear()
        self._alias_keys.clear()
        self._title_index.clear()
        self._df.clear()
        self._token_index.clear()
        self._doc_count = 0
        self.last_repeat = False

    def __len__(self) -> int:
        return len(self._recent)


def clean_text(text: str) -> str:
    """清洗文本，去除多余空白、HTML 标签等，提高去重准确率"""
    if not text:
        return ""
    # 去 HTML 标签
    text = re.sub(r"<[^>]+>", "", text)
    # 去多余空白
    text = re.sub(r"\s+", " ", text).strip()
    # 去常见前缀标记
    text = re.sub(r"^【[^】]*】", "", text)
    text = re.sub(r"^\[.*?\]", "", text)
    return text.strip()
