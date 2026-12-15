"""
利好公司分析器 - 使用 LLM 分析每条资讯最利好的 A 股公司

优化策略：
- 批量分析（一批送多条资讯），节省 API 调用次数和时间
- 只分析达到最低重要性的资讯
- 有最大分析条数上限
- 结果缓存（按内容 hash），避免重复分析
"""
import asyncio
import hashlib
import json
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from loguru import logger

from models import NewsItem
from utils.importance_rubric import is_red_item
from utils.llm_client import LLMClient


# 系统提示词
_SYSTEM_PROMPT = """你是一位资深 A 股行业分析师，擅长从财经资讯中挖掘受益标的。
你的任务是分析每条资讯对 A 股上市公司的影响，找出最利好的公司。

分析原则：
1. 只分析 A 股上市公司（代码 6 位，主板/创业板/科创板/北交所）
2. 优先考虑主营业务直接相关的公司，而非概念沾边的
3. 利好程度要实事求是，不要夸大
4. 如果资讯是利空性的（如行业监管收紧、业绩暴雷），"利好公司"可以是空数组
5. 如果资讯不涉及具体公司或行业，返回空数组

请严格按 JSON 格式返回，不要输出额外的解释文字。"""


# 用户提示模板
_USER_PROMPT_TEMPLATE = """请分析以下财经资讯，对每条资讯判断最利好的 5 家 A 股上市公司，按利好程度从高到低排序。

返回 JSON 数组格式：
[
  {{
    "id": "资讯ID",
    "benefit_companies": [
      {{
        "code": "股票代码(6位)",
        "name": "公司名称",
        "reason": "一句话说明利好逻辑",
        "score": 5
      }}
    ]
  }}
]

字段说明：
- id: 资讯的唯一标识（与输入一致）
- benefit_companies: 利好公司数组，最多 5 家，按利好程度从高到低
- code: A 股股票代码，6 位数字
- name: 公司简称
- reason: 一句话说明为什么利好这家公司（不超过 30 字）
- score: 利好程度评分，1-5 分（5=最大利好，1=轻微利好）

如果资讯无法判断利好哪些公司，benefit_companies 返回空数组。

每条资讯的格式: [序号] ID|来源|重要性|标题|内容

=== 资讯列表 ===

{news_list}
"""


class BenefitAnalyzer:
    """利好公司分析器"""

    def __init__(self, llm: LLMClient, config: Optional[dict] = None):
        self.llm = llm
        config = config or {}
        self.batch_size = config.get("batch_size", 15)
        # 0 或空表示不设上限；正数才截断
        self.max_analyze = int(config.get("max_analyze", 0) or 0)
        self.min_importance = config.get("min_importance", 2)
        self.concurrency = max(1, int(config.get("concurrency", 1)))
        content_chars = config.get("content_chars", {}) or {}
        self.content_high = int(content_chars.get("high", 800))
        self.content_normal = int(content_chars.get("normal", 400))
        self.content_low = int(content_chars.get("low", 200))
        self.results_dir = config.get("results_dir", "")
        dedup_cfg = config.get("benefit_dedup", {}) or {}
        self.dedup_enabled = bool(dedup_cfg.get("enabled", False))
        self.dedup_dry_run = bool(dedup_cfg.get("dry_run", False))
        self.dedup_min_repeat = max(2, int(dedup_cfg.get("min_repeat", 2) or 2))
        self.dedup_max_keep = max(1, int(dedup_cfg.get("max_keep", 1) or 1))
        self.dedup_single = bool(dedup_cfg.get("dedup_single", False))
        self.dedup_scope = str(dedup_cfg.get("scope", "run") or "run").lower()
        self.dedup_removed = 0
        self._write_lock = threading.Lock()
        self.last_stats: Dict[str, int] = {}
        self._retry_count = 0
        self._cache: Dict[str, List[dict]] = {}  # hash -> benefit_stocks
        self._id_cache: Dict[str, List[dict]] = {}  # id -> benefit_stocks
        self.system_prompt = self._load_system_prompt(config)
        self.allow_legacy_cache = bool(config.get("allow_legacy_cache", False))
        self.cache_key = hashlib.sha1(
            "|".join([
                str(getattr(llm, "provider", "")),
                str(getattr(llm, "model", "")),
                self.system_prompt,
                str(self.content_high),
                str(self.content_normal),
                str(self.content_low),
            ]).encode("utf-8")
        ).hexdigest()
        self._load_cached_results()

    def _load_cached_results(self) -> None:
        """加载历史 llm_results_*.jsonl，按 id 跳过已分析条目。"""
        if not self.results_dir:
            return
        skipped = 0
        for path in sorted(Path(self.results_dir).glob("llm_results_*.jsonl")):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            rec = json.loads(line)
                        except ValueError:
                            continue
                        rid = str(rec.get("id") or "")
                        if not rid:
                            continue
                        rec_key = rec.get("cache_key")
                        if rec_key != self.cache_key and not (
                            rec_key is None and self.allow_legacy_cache
                        ):
                            skipped += 1
                            continue
                        self._id_cache[rid] = self._normalize_benefits(
                            rec.get("benefit_companies")
                        )
            except OSError as e:
                logger.warning(f"[利好分析] 读取历史结果失败 {path}: {e}")
        if self._id_cache:
            logger.info(
                f"[利好分析] 已加载历史结果 {len(self._id_cache)} 条"
                + (f"，跳过指纹不匹配 {skipped} 条" if skipped else "")
            )
        elif skipped:
            logger.warning(
                f"[利好分析] 历史结果 {skipped} 条与当前模型/prompt 不匹配，"
                "本次将重新分析；如确认复用旧结果请设 llm.allow_legacy_cache: true"
            )

    @staticmethod
    def _load_system_prompt(config: dict) -> str:
        """加载财经分析 prompt overlay；文件不存在时只使用内置提示词。"""
        base = _SYSTEM_PROMPT
        prompt_file = config.get("prompt_file", "prompts/finance_news_analyst.md")
        path = Path(prompt_file)
        if not path.is_absolute():
            path = Path(__file__).resolve().parent.parent / path
        try:
            if path.exists():
                overlay = path.read_text(encoding="utf-8").strip()
                if overlay:
                    logger.info(f"[利好分析] 已加载财经分析 prompt: {path}")
                    return f"{base}\n\n---\n\n{overlay}"
        except OSError as e:
            logger.warning(f"[利好分析] 读取 prompt 失败，使用内置提示词: {e}")
        return base

    def _content_hash(self, item: NewsItem) -> str:
        """计算内容 hash 用于缓存"""
        text = f"{item.title}\x00{item.content}\x00{item.importance}"
        return hashlib.md5(text.encode("utf-8")).hexdigest()

    def _build_news_text(self, items: List[NewsItem]) -> str:
        """构建资讯列表：每条压成一行 [序号] ID|来源|重要性|标题|内容。

        旧格式每个字段一行、带缩进和中文标签，实测 1564 条光是标签和空行就
        占了 88k 字符。这里只改用户侧的排版（system prompt 不动，缓存指纹照旧）。
        """
        lines = []
        for i, item in enumerate(items, 1):
            title = (item.title or "(无标题)").replace("\n", " ").strip()
            content = self._clip_content(item).replace("\n", " ").strip()
            if content == title:
                content = ""
            source = item.source_name or item.source
            imp = "RED" if is_red_item(item) else str(item.importance)
            line = f"[{i}] {item.id}|{source}|{imp}|{title}"
            if content:
                line += f"|{content}"
            lines.append(line)
        return "\n".join(lines)

    def _clip_content(self, item: NewsItem) -> str:
        """按重要性自适应截断：高重要性保留更多，长文保留头+尾。"""
        content = (item.content or "").strip()
        if is_red_item(item) or item.importance >= 4:
            limit = self.content_high
        elif item.importance >= 3:
            limit = self.content_normal
        else:
            limit = self.content_low
        if len(content) <= limit:
            return content
        head = int(limit * 0.75)
        tail = limit - head
        return f"{content[:head].rstrip()}\n……\n{content[-tail:].lstrip()}"

    def _append_jsonl(self, name: str, records: List[dict]) -> None:
        if not self.results_dir or not records:
            return
        path = Path(self.results_dir) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._write_lock:
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                for rec in records:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def _persist_payload(self, items: List[NewsItem]) -> None:
        """记录实际发送给 LLM 的紧凑载荷，便于审计。"""
        date = datetime.now().strftime("%Y%m%d")
        records = [{
            "id": item.id,
            "source": item.source,
            "source_name": item.source_name,
            "importance": item.importance,
            "title": item.title,
            "content": self._clip_content(item),
        } for item in items]
        self._append_jsonl(f"llm_payload_{date}.jsonl", records)

    def _persist_results(self, results: List[dict]) -> None:
        date = datetime.now().strftime("%Y%m%d")
        for rec in results:
            if isinstance(rec, dict):
                rec.setdefault("cache_key", self.cache_key)
                rec.setdefault("model", str(getattr(self.llm, "model", "")))
        self._append_jsonl(f"llm_results_{date}.jsonl", results)

    async def analyze_items(self, items: List[NewsItem]) -> int:
        """
        批量分析一批资讯的利好公司。

        直接修改传入的 NewsItem 对象，设置 benefit_stocks 字段。

        返回实际分析的条数。
        """
        if not items:
            return 0
        self._retry_count = 0
        self.dedup_removed = 0

        # 筛选需要分析的资讯
        to_analyze = []
        skipped_by_importance = 0
        cache_hits = 0
        for item in items:
            # 重要性过滤
            if item.importance < self.min_importance and not is_red_item(item):
                skipped_by_importance += 1
                continue
            # 历史结果按 id 命中，跨运行不重复调用 LLM
            if item.id and str(item.id) in self._id_cache:
                item.benefit_stocks = self._id_cache[str(item.id)]
                cache_hits += 1
                continue
            # 缓存命中
            h = self._content_hash(item)
            if h in self._cache:
                item.benefit_stocks = self._cache[h]
                cache_hits += 1
                continue
            # 加入待分析列表
            to_analyze.append((item, h))

        logger.info(
            f"[利好分析] 候选 {len(items)} 条：重要性过滤 {skipped_by_importance} 条，"
            f"缓存命中 {cache_hits} 条，待分析 {len(to_analyze)} 条"
        )
        if not to_analyze:
            self._dedup_run_items(items)
            return 0

        eligible_count = len(to_analyze)
        # 控制最大分析数
        if self.max_analyze > 0 and len(to_analyze) > self.max_analyze:
            # 按重要性倒序取前 N 条
            to_analyze.sort(
                key=lambda x: (0 if is_red_item(x[0]) else 1, -int(x[0].importance or 0))
            )
            truncated = len(to_analyze) - self.max_analyze
            to_analyze = to_analyze[: self.max_analyze]
            logger.warning(
                f"[利好分析] max_analyze={self.max_analyze}，截断 {truncated} 条"
            )

        logger.info(f"[利好分析] 待分析 {len(to_analyze)} 条，每批 {self.batch_size} 条")
        self._persist_payload([item for item, _ in to_analyze])
        sent_count = len(to_analyze)

        # 分批分析：concurrency > 1 时并行请求，降低总墙钟时间
        batches = [
            to_analyze[i : i + self.batch_size]
            for i in range(0, len(to_analyze), self.batch_size)
        ]

        def apply_results(batch, results):
            result_map = {
                str(r.get("id")): self._normalize_benefits(r.get("benefit_companies"))
                for r in results
                if isinstance(r, dict) and r.get("id")
            }
            candidates = [
                (item, h, result_map.get(str(item.id), []))
                for item, h in batch
            ]
            candidates = self._dedup_batch(candidates)
            matched = 0
            for item, h, normalized in candidates:
                item.benefit_stocks = normalized
                self._cache[h] = normalized
                if str(item.id) in result_map:
                    matched += 1
            return matched, len(batch) - matched

        total_analyzed = 0
        if self.concurrency > 1:
            sem = asyncio.Semaphore(self.concurrency)

            async def run_batch(batch):
                async with sem:
                    try:
                        results = await self._analyze_with_retry(
                            [item for item, _ in batch]
                        )
                        return apply_results(batch, results)
                    except Exception as e:
                        self._log_llm_error(e)
                        return 0, len(batch)

            outcomes = await asyncio.gather(*(run_batch(b) for b in batches))
            total_analyzed = sum(x[0] for x in outcomes)
            total_missing = sum(x[1] for x in outcomes)
            logger.info(
                f"[利好分析] 并发完成 {len(batches)} 批，"
                f"并发={self.concurrency}，匹配 {total_analyzed}/{len(to_analyze)}，"
                f"未匹配 {total_missing}"
            )
        else:
            total_missing = 0
            for i, batch in enumerate(batches, 1):
                try:
                    results = await self._analyze_with_retry(
                        [item for item, _ in batch]
                    )
                    matched, missing = apply_results(batch, results)
                    total_analyzed += matched
                    total_missing += missing
                    logger.info(
                        f"[利好分析] 第 {i}/{len(batches)} 批完成，"
                        f"匹配 {total_analyzed}/{len(to_analyze)}，未匹配 {total_missing}"
                    )
                except Exception as e:
                    self._log_llm_error(e)
                    total_missing += len(batch)

        # 跨批次的最终去重：前面每批各做一次，仍无法比较不同批次。
        self._dedup_run_items(items)

        logger.info(
            f"[利好分析] 全部完成：发送 {len(to_analyze)} 条，"
            f"匹配 {total_analyzed} 条，未匹配 {total_missing} 条"
        )
        with_benefit = sum(1 for item, _ in to_analyze if item.benefit_stocks)
        self.last_stats = {
            "candidates": len(items),
            "skipped_importance": skipped_by_importance,
            "cache_hits": cache_hits,
            "eligible": eligible_count,
            "sent": sent_count,
            "matched": total_analyzed,
            "missing": total_missing,
            "with_benefit": with_benefit,
            "empty_benefit": total_analyzed - with_benefit,
            "retries": self._retry_count,
            "dedup_removed": self.dedup_removed,
        }
        if hasattr(self.llm, "usage_summary"):
            usage = self.llm.usage_summary()
            self.last_stats.update({
                "llm_calls": usage.get("calls", 0),
                "prompt_tokens": usage.get("prompt_tokens", 0),
                "completion_tokens": usage.get("completion_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0),
                "estimated_cost": usage.get("estimated_cost", 0),
            })
        logger.info(
            f"[漏斗][LLM] 候选 {len(items)} → 重要性过滤 -{skipped_by_importance} "
            f"→ 缓存命中 {cache_hits} → 发送 {sent_count} "
            f"→ 匹配 {total_analyzed}（有公司 {with_benefit} / 空 {total_analyzed - with_benefit}）"
            f" → 未匹配 {total_missing}；补分析 {self._retry_count} 次"
        )
        return total_analyzed

    async def _analyze_with_retry(self, items: List[NewsItem],
                                  depth: int = 0) -> List[dict]:
        """对 LLM 漏回的 id 做一次补分析；整批无结果时再拆半重试一次。"""
        results = await self._analyze_batch(items)
        returned = {str(r.get("id")) for r in results if isinstance(r, dict) and r.get("id")}
        missing = [item for item in items if str(item.id) not in returned]

        if missing and len(missing) < len(items):
            self._retry_count += 1
            logger.warning(
                f"[利好分析] 批次漏回 {len(missing)}/{len(items)} 条，启动补分析"
            )
            try:
                retry = await self._analyze_batch(missing)
            except Exception as e:
                logger.error(f"[利好分析] 补分析失败，保留已得结果: {e}")
                retry = []
            results.extend(retry)
            returned = {
                str(r.get("id")) for r in results
                if isinstance(r, dict) and r.get("id")
            }
            missing = [item for item in items if str(item.id) not in returned]

        # 整批解析失败/全漏回：拆成两半再试一次
        if missing and len(missing) == len(items) and len(items) > 1 and depth < 1:
            self._retry_count += 1
            mid = len(items) // 2
            left = await self._analyze_with_retry(items[:mid], depth + 1)
            right = await self._analyze_with_retry(items[mid:], depth + 1)
            results.extend(left)
            results.extend(right)
            returned = {
                str(r.get("id")) for r in results
                if isinstance(r, dict) and r.get("id")
            }
            missing = [item for item in items if str(item.id) not in returned]

        if missing:
            logger.error(
                f"[利好分析] 补分析后仍缺 {len(missing)} 条: "
                f"{[item.id for item in missing[:10]]}"
            )

        # 按 id 去重，保留首次结果
        dedup = {}
        for r in results:
            if isinstance(r, dict) and r.get("id"):
                dedup.setdefault(str(r["id"]), r)
        return list(dedup.values())

    async def _analyze_batch(self, items: List[NewsItem]) -> List[dict]:
        """
        调用 LLM 分析一批资讯。
        返回 [{id, benefit_companies: [{code, name, reason, score}]}]
        """
        news_text = self._build_news_text(items)
        user_prompt = _USER_PROMPT_TEMPLATE.format(news_list=news_text)

        # 异步调用（在线程池中运行同步的 LLM 调用）
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(
            None,
            lambda: self.llm.chat_json(user_prompt, system=self.system_prompt),
        )

        if isinstance(result, dict):
            for key in ("results", "data", "items"):
                if isinstance(result.get(key), list):
                    result = result[key]
                    break
            else:
                result = [result] if result.get("id") else []
        if not result or not isinstance(result, list):
            logger.warning("[利好分析] LLM 返回格式异常")
            return []

        cleaned = [r for r in result if isinstance(r, dict) and r.get("id")]
        self._persist_results(cleaned)
        return cleaned

    def _dedup_batch(self, candidates, scope_label: str = "本批"):
        """同一批内，相同代码集合只保留优先级最高的一条。

        candidates: [(NewsItem, hash, normalized_benefits), ...]
        """
        if not self.dedup_enabled or len(candidates) < 2:
            return candidates

        groups = {}
        for item, h, benefits in candidates:
            codes = tuple(sorted({
                str(b.get("code")) for b in benefits
                if isinstance(b, dict) and b.get("code")
            }))
            if not codes:
                continue
            if len(codes) == 1 and not self.dedup_single:
                continue
            groups.setdefault(codes, []).append((item, h, benefits))

        for codes, group in groups.items():
            if len(group) < self.dedup_min_repeat:
                continue

            def rank(row):
                item, _, benefits = row
                max_score = max(
                    (int(b.get("score", 1)) for b in benefits), default=0
                )
                # 高重要性优先，其次高评分，再次早发布
                return (
                    0 if is_red_item(item) else 1,
                    -int(getattr(item, "importance", 0) or 0),
                    -max_score,
                    float(getattr(item, "publish_time", 0) or 0),
                    str(getattr(item, "id", "")),
                )

            group.sort(key=rank)
            # 高重要性只保证排序优先，不表示整组豁免；否则多条 5 星
            # 同组合仍会全部保留，违背去重目的。
            ordered = sorted(group, key=rank)
            keep = ordered[: self.dedup_max_keep]
            remove = ordered[self.dedup_max_keep :]
            if not remove:
                continue
            self.dedup_removed += len(remove)
            logger.warning(
                f"[利好去重] {scope_label}内 {codes} 重复 {len(group)} 条，"
                f"保留 {[str(x[0].id) for x in keep]}，"
                f"{'预演清空' if self.dedup_dry_run else '清空'} "
                f"{[str(x[0].id) for x in remove]}"
            )
            if not self.dedup_dry_run:
                for _, h, _ in remove:
                    self._cache[h] = []
                for item, _, _ in remove:
                    item.benefit_stocks = []
                self._persist_results([
                    {
                        "id": str(item.id),
                        "benefit_companies": [],
                        "dedup_of": str(keep[0][0].id) if keep else "",
                    }
                    for item, _, _ in remove
                ])
                # 用新列表替换，避免修改 result_map 的引用
                for idx, row in enumerate(candidates):
                    if any(row[0] is x[0] for x in remove):
                        candidates[idx] = (row[0], row[1], [])
        return candidates

    def _log_llm_error(self, error: Exception) -> None:
        """把常见 LLM 报错翻译成可执行提示。"""
        text = str(error)
        logger.error(f"[利好分析] 批次分析失败: {text}")
        if "401" in text or "Invalid API-key" in text:
            base_url = str(getattr(self.llm, "base_url", "") or "")
            model = str(getattr(self.llm, "model", "") or "")
            logger.error(
                "[利好分析] 鉴权失败。请检查："
                f"端点={base_url or '未配置'}，模型={model or '未配置'}；"
                "Token Plan 端点必须用 Token Plan 专用 Key"
                "（QWEN_TOKEN_PLAN_API_KEY，sk-sp- 开头），"
                "按量计费的 DASHSCOPE_API_KEY 不能用于该端点"
            )
        elif "model" in text.lower() and ("not found" in text.lower() or "invalid" in text.lower()):
            logger.error(
                f"[利好分析] 模型 ID 可能不正确: "
                f"{getattr(self.llm, 'model', '')}"
            )
        elif "404" in text:
            logger.error(
                f"[利好分析] 端点可能不正确: {getattr(self.llm, 'base_url', '')}"
            )

    def _dedup_run_items(self, items) -> None:
        """对本次运行的全部 items 做跨批去重（含缓存命中项）。"""
        if not self.dedup_enabled or self.dedup_scope != "run":
            return
        candidates = [
            (item, self._content_hash(item), item.benefit_stocks)
            for item in items
            if item.benefit_stocks
        ]
        self._dedup_batch(candidates, scope_label="本次运行")

    @staticmethod
    def _normalize_benefits(raw) -> List[dict]:
        """严格清洗 LLM 返回的受益公司，过滤编造/非法代码/越界评分。"""
        if not isinstance(raw, list):
            return []
        normalized = []
        seen = set()
        for b in raw:
            if not isinstance(b, dict):
                continue
            code = str(b.get("code", "")).strip()
            name = str(b.get("name", "")).strip()
            reason = str(b.get("reason", "")).strip()
            if not re.fullmatch(r"\d{6}", code):
                continue
            if not name or not reason:
                continue
            try:
                score = int(b.get("score", 0))
            except (TypeError, ValueError):
                continue
            if not 1 <= score <= 5 or code in seen:
                continue
            seen.add(code)
            normalized.append({
                "code": code,
                "name": name,
                "reason": reason[:60],
                "score": score,
            })
            if len(normalized) >= 5:
                break
        return normalized
