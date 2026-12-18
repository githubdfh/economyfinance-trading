"""信息权重 W v0.2 评分器（Rubric v3.0 的主判定源）。

接入点：scheduler 在抓取/去重之后、利好分析与报表之前调用。
- 当 `all_items=True`（Rubric 模式）时，对所有新 canonical 资讯评分，不受
  min_importance/max_items 截断；结果挂回 NewsItem 的 W 字段，由 scheduler 映射为
  importance（W0→1…W4→5；RED 单列）。
- 仍保留 `InformationWeightShadow` 旧类名/旧 shadow 调用方式（默认 all_items=False），
  便于历史单测与离线对照；失败只记录日志，不阻断主流程。
- 评分 prompt 来自 `utils.information_weight`，只取文档 §0–§10，防示例泄漏。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
from pathlib import Path
from typing import List

from loguru import logger

from models import NewsItem
from utils.information_weight import (
    PROMPT_SHA,
    SYSTEM_PROMPT,
    WEIGHT_VERSION,
    extract_records,
    make_result_record,
)


class InformationWeightShadow:
    def __init__(self, client, config: dict | None = None):
        config = config or {}
        self.client = client
        self.batch_size = max(1, int(config.get("batch_size", 5)))
        self.concurrency = max(1, int(config.get("concurrency", 2)))
        self.min_importance = int(config.get("min_importance", 1))
        self.max_items = int(config.get("max_items", 50))
        self.max_failures = max(1, int(config.get("max_failures", 3)))
        self.use_cache = bool(config.get("use_cache", True))
        self.results_dir = Path(config.get("results_dir") or "./output/information_weight")
        self.last_stats: dict = {}
        self._cache: dict[str, dict] = self._load_cache() if self.use_cache else {}

    @staticmethod
    def _uid(item: NewsItem) -> str:
        if item.source and item.id:
            return f"{item.source}:{item.id}"
        raw = f"{item.title}\n{(item.content or '')[:200]}"
        return "hash:" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]

    @staticmethod
    def _cache_key(item: NewsItem) -> str:
        raw = f"{item.title}\n{(item.content or '')[:500]}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]

    def _load_cache(self) -> dict[str, dict]:
        """跨运行按 title+content[:500] 复用已评过的 W，避免重跑重复计费。"""
        cache: dict[str, dict] = {}
        if not self.results_dir.exists():
            return cache
        for path in sorted(self.results_dir.glob("weights_*.jsonl")):
            try:
                with path.open(encoding="utf-8") as f:
                    for line in f:
                        try:
                            row = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        key = row.get("cache_key")
                        if key and row.get("weight"):
                            cache[key] = row
            except OSError:
                continue
        return cache

    @staticmethod
    def _is_quota_or_rate_limit(exc: Exception) -> bool:
        """429/配额耗尽/限流：重试无益，应立即中止剩余批次，让主流程 fallback。"""
        text = f"{type(exc).__name__}: {exc}".lower()
        return any(token in text for token in (
            "quota", "rate_limit", "ratelimit", "rate limit",
            "too many requests", "error code: 429", "429 -",
        ))

    async def _analyze_batch(self, batch: List[NewsItem]) -> dict:
        uids = [self._uid(x) for x in batch]
        payload = [
            {"i": i, "title": x.title, "content": (x.content or "")[:500]}
            for i, x in enumerate(batch, 1)
        ]
        loop = asyncio.get_running_loop()
        raw = await loop.run_in_executor(
            None,
            lambda: self.client.chat(json.dumps(payload, ensure_ascii=False), system=SYSTEM_PROMPT),
        )
        return extract_records(raw, uids)

    async def analyze_items(self, items: List[NewsItem], all_items: bool = False) -> dict:
        self.last_stats = {
            "candidates": len(items or []), "sent": 0, "matched": 0, "missing": 0,
            "batches": 0, "attempted_batches": 0, "failed_batches": 0,
            "aborted": False, "aborted_reason": "",
        }
        if not items:
            return self.last_stats

        # 按 uid 去重；Rubric 模式全量评分，旧 shadow 模式按重要性门槛/上限截断。
        min_importance = 0 if all_items else self.min_importance
        max_items = 0 if all_items else self.max_items
        seen, candidates = set(), []
        for item in items:
            if int(getattr(item, "importance", 0) or 0) < min_importance:
                continue
            uid = self._uid(item)
            if uid in seen:
                continue
            seen.add(uid)
            candidates.append((uid, item, self._cache_key(item)))
        candidates.sort(key=lambda x: -int(getattr(x[1], "importance", 0) or 0))
        eligible = len(candidates)
        if max_items > 0:
            candidates = candidates[:max_items]

        self.last_stats.update({"eligible": eligible})
        if not candidates:
            return self.last_stats

        cache_hits = sum(1 for _, _, key in candidates if key in self._cache)
        to_analyze = [c for c in candidates if c[2] not in self._cache]
        self.last_stats.update({"cache_hits": cache_hits})
        out = []
        aborted = False
        aborted_reason = ""
        state = {"attempted_batches": 0, "attempted_items": 0, "failed_batches": 0,
                 "aborted_reason": ""}
        batches = []
        if to_analyze:
            batches = [to_analyze[i:i + self.batch_size]
                       for i in range(0, len(to_analyze), self.batch_size)]
            sem = asyncio.Semaphore(self.concurrency)
            results: dict[str, dict] = {}
            abort_event = asyncio.Event()

            async def run(batch):
                async with sem:
                    if abort_event.is_set():
                        return {}
                    state["attempted_batches"] += 1
                    state["attempted_items"] += len(batch)
                    try:
                        return await self._analyze_batch([x[1] for x in batch])
                    except Exception as e:  # noqa: BLE001 - scoring must not break main pipeline
                        state["failed_batches"] += 1
                        if self._is_quota_or_rate_limit(e):
                            first_abort = not abort_event.is_set()
                            abort_event.set()
                            state["aborted_reason"] = "quota"
                            if first_abort:
                                logger.warning(
                                    f"[信息权重] 429/配额耗尽，已中止剩余批次"
                                    f"（已尝试 {state['attempted_batches']}/{len(batches)} 批）: "
                                    f"{type(e).__name__}: {e}"
                                )
                        else:
                            logger.warning(
                                f"[信息权重] batch 失败（跳过）: {type(e).__name__}: {e}"
                            )
                            if state["failed_batches"] >= self.max_failures and not abort_event.is_set():
                                abort_event.set()
                                state["aborted_reason"] = "max_failures"
                                logger.warning(
                                    f"[信息权重] 累计失败 {state['failed_batches']} 批，"
                                    "已中止剩余批次"
                                )
                        return {}

            got = await asyncio.gather(*(run(b) for b in batches))
            for mapping in got:
                results.update(mapping)
            aborted = abort_event.is_set()
            aborted_reason = state["aborted_reason"]

            for uid, item, cache_key in to_analyze:
                rec = results.get(uid)
                if rec is None:
                    continue
                row = make_result_record(uid, item, rec)
                row["cache_key"] = cache_key
                row["prompt_sha"] = PROMPT_SHA
                row["model"] = getattr(self.client, "model", "")
                row["scored_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                out.append(row)

        if out:
            self.results_dir.mkdir(parents=True, exist_ok=True)
            path = self.results_dir / f"weights_{time.strftime('%Y%m%d')}.jsonl"
            with path.open("a", encoding="utf-8") as f:
                for row in out:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            for row in out:
                self._cache[row["cache_key"]] = row
            self.last_stats["report_file"] = str(path)

        # 把 W 挂回 NewsItem（缓存命中同样挂回，供 scheduler 映射 importance 并入库）
        matched = 0
        for _uid, item, key in candidates:
            row = self._cache.get(key)
            if not row or not row.get("weight"):
                continue
            w = row["weight"]
            item.info_weight = float(w.get("raw_w", w.get("base", 0)) or 0)
            item.info_weight_band = str(w.get("band") or "")
            item.info_weight_reason = str(row.get("why") or "")[:300]
            matched += 1

        self.last_stats.update({
            "sent": state["attempted_items"],
            "matched": matched,
            "missing": len(to_analyze) - len(out),
            "batches": len(batches),
            "attempted_batches": state["attempted_batches"],
            "failed_batches": state["failed_batches"],
            "aborted": aborted,
            "aborted_reason": aborted_reason,
            "usage": self.client.usage_summary() if hasattr(self.client, "usage_summary") else {},
        })
        return self.last_stats
