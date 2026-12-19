"""信息权重 W v0.2 评分器（Rubric v3.0 的主判定源）。

接入点：scheduler 在抓取/去重之后、利好分析与报表之前调用。
- `all_items=True`（Rubric 模式）对所有新 canonical 评分；结果挂回 NewsItem 的 W 字段。
- 失败不阻断主流程；429/配额耗尽/请求超时立即中止剩余批次，已完成批次增量落盘。
- 保留 `InformationWeightShadow` 旧类名/旧 shadow 调用方式（默认 all_items=False）。
- 评分 prompt 来自 `utils.information_weight`（冻结文件，防示例泄漏）。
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
        self.progress_every = max(1, int(config.get("progress_every", 10)))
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
    def _fatal_reason(exc: Exception) -> str:
        """返回需要立即中止剩余批次的原因（空串=普通失败，可继续别的批次）。"""
        text = f"{type(exc).__name__}: {exc}".lower()
        if any(token in text for token in (
            "quota", "rate_limit", "ratelimit", "rate limit",
            "too many requests", "error code: 429", "429 -",
        )):
            return "quota"
        if any(token in text for token in (
            "timeout", "timed out", "connection error", "connecterror",
            "api connection", "apiconnection", "remoteprotocol", "connection reset",
        )):
            return "transport"
        return ""

    def _append_result_rows(self, rows: List[dict], path: Path) -> None:
        """每成功一批就追加落盘并更新内存缓存，进程中断也不丢已评分结果。"""
        self.results_dir.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        for row in rows:
            self._cache[row["cache_key"]] = row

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
        out: list[dict] = []
        aborted = False
        aborted_reason = ""
        state = {"attempted_batches": 0, "attempted_items": 0, "failed_batches": 0,
                 "completed_batches": 0, "scored": 0, "aborted_reason": ""}
        batches = []
        report_path: Path | None = None
        if to_analyze:
            batches = [to_analyze[i:i + self.batch_size]
                       for i in range(0, len(to_analyze), self.batch_size)]
            report_path = self.results_dir / f"weights_{time.strftime('%Y%m%d')}.jsonl"
            sem = asyncio.Semaphore(self.concurrency)
            abort_event = asyncio.Event()
            logger.info(
                f"[信息权重] 开始评分 {len(to_analyze)} 条 / {len(batches)} 批"
                f"（批大小 {self.batch_size}，并发 {self.concurrency}）"
            )

            async def run(batch):
                async with sem:
                    if abort_event.is_set():
                        return []
                    state["attempted_batches"] += 1
                    state["attempted_items"] += len(batch)
                    try:
                        mapping = await self._analyze_batch([x[1] for x in batch])
                    except Exception as e:  # noqa: BLE001 - scoring must not break main pipeline
                        state["failed_batches"] += 1
                        reason = self._fatal_reason(e)
                        if reason:
                            first_abort = not abort_event.is_set()
                            abort_event.set()
                            state["aborted_reason"] = reason
                            if first_abort:
                                label = "429/配额耗尽" if reason == "quota" else "请求超时/连接失败"
                                logger.warning(
                                    f"[信息权重] {label}，已中止剩余批次"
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
                        return []

                    rows = []
                    for uid, item, cache_key in batch:
                        rec = mapping.get(uid)
                        if rec is None:
                            continue
                        row = make_result_record(uid, item, rec)
                        row["cache_key"] = cache_key
                        row["prompt_sha"] = PROMPT_SHA
                        row["model"] = getattr(self.client, "model", "")
                        row["scored_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                        rows.append(row)
                    if rows:
                        self._append_result_rows(rows, report_path)
                        state["scored"] += len(rows)
                    state["completed_batches"] += 1
                    if (state["completed_batches"] % self.progress_every == 0
                            or state["completed_batches"] == len(batches)):
                        logger.info(
                            f"[信息权重] 进度 {state['completed_batches']}/{len(batches)} 批，"
                            f"已评分 {state['scored']}/{len(to_analyze)}，缓存 {cache_hits}"
                        )
                    return rows

            outcomes = await asyncio.gather(*(run(b) for b in batches))
            for rows in outcomes:
                out.extend(rows)
            aborted = abort_event.is_set()
            aborted_reason = state["aborted_reason"]

        if out and report_path is not None:
            self.last_stats["report_file"] = str(report_path)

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
            "completed_batches": state["completed_batches"],
            "aborted": aborted,
            "aborted_reason": aborted_reason,
            "usage": self.client.usage_summary() if hasattr(self.client, "usage_summary") else {},
        })
        return self.last_stats
