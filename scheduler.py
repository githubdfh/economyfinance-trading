"""
信号收集调度器 - 核心协调模块

负责：
1. 根据配置启动/停止各数据源爬虫
2. 统一接收消息，跨源去重
3. 分发到各存储后端（数据库、文件、推送）
4. 统计监控

两种运行模式：
- 持续模式（realtime）：7x24 小时轮询/实时推送，一直运行
- 批量模式（batch）：抓取指定时间窗口内的历史消息，完成后退出
"""
import asyncio
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from loguru import logger

from models import NewsItem
from spiders import SPIDER_MAP, BaseSpider
from storage.sqlite_storage import SQLiteStorage
from storage.json_storage import JsonFileStorage
from utils.config import load_config, resolve_path
from utils.content_filter import is_unreadable
from utils.dedup import DedupEngine, clean_text
from utils.exchange_calendar import (
    CST,
    calendar_info,
    check_official_update_cached,
    load_non_trading_days,
)
from utils.importance_rubric import (
    BAND_TO_IMPORTANCE,
    LEGACY_BAND,
    RED_BAND,
    is_red_item,
    map_w_band_to_importance,
)
from utils.lang_filter import is_news_chinese
from utils.logger import setup_logger
from utils.http_client import HttpClient
from utils.rubric_v1 import classify as rubric_classify
from utils.trading_calendar import calc_batch_window, format_ts, iter_window_days


class SignalCollector:
    """财经信号收集器 - 总调度"""

    def __init__(self, config_path: Optional[str] = None, debug: bool = False):
        self.config = load_config(config_path)
        if debug:
            self.config.setdefault("logging", {})["level"] = "DEBUG"
        self._setup_logging()

        self.spiders: Dict[str, BaseSpider] = {}
        self._running = False

        # 去重/折叠引擎
        dedup_cfg = self.config.get("dedup", {})
        fold_cfg = dedup_cfg.get("fold", {}) or {}
        self.fold_enabled = fold_cfg.get("enabled", True)
        self.max_folded = int(fold_cfg.get("max_folded", 12))
        # 本地语义向量（bge-small-zh / fastembed，可选）：缺失时退回纯词面规则
        embed_cfg = fold_cfg.get("embedding") or {}
        self.embedder = None
        if embed_cfg.get("enabled", True):
            try:
                from utils.embeddings import EmbeddingStore

                self.embedder = EmbeddingStore(
                    model_name=embed_cfg.get("model", "BAAI/bge-small-zh-v1.5"),
                    cache_path=embed_cfg.get("cache_path", "./data/embedding_cache.db"),
                    model_path=embed_cfg.get("model_path", ""),
                )
                logger.info(
                    f"[去重] embedding 已启用: {self.embedder.model_name}"
                    f"（阈值 {embed_cfg.get('threshold', 0.82)}）"
                )
            except Exception as e:
                logger.warning(f"[去重] embedding 初始化失败，退回纯词面规则: {e}")
                self.embedder = None
        self.dedup = DedupEngine(
            max_size=dedup_cfg.get("window_size", 20000),
            window_hours=fold_cfg.get("window_hours", dedup_cfg.get("window_hours", 48)),
            title_threshold=fold_cfg.get("title_threshold", 0.85),
            content_threshold=fold_cfg.get("content_threshold", 0.80),
            fuzzy=fold_cfg.get("fuzzy", True),
            topic_threshold=float(fold_cfg.get("topic_threshold", 0.30)),
            topic_title_threshold=float(fold_cfg.get("topic_title_threshold", 0.22)),
            topic_same_source_threshold=float(
                fold_cfg.get("topic_same_source_threshold", 0.50)
            ),
            topic_quad_threshold=float(fold_cfg.get("topic_quad_threshold", 0.15)),
            topic_quad_cos=float(fold_cfg.get("topic_quad_cos", 0.45)),
            embedder=self.embedder,
            topic_embedding_threshold=float(embed_cfg.get("threshold", 0.82)),
        )

        # 旧 type5-v1.5 / v2.0 规则与语义校准已归档：W-rubric 为唯一主判定。
        # 仅在 W 不可用（关闭/缺 key/全部失败）时，由 _fallback_legacy_rubric() 调旧规则兜底。
        self.rubric_semantic = None

        # 存储
        output_cfg = self.config.get("output", {})
        self.db_storage: Optional[SQLiteStorage] = None
        self.json_storage: Optional[JsonFileStorage] = None

        if output_cfg.get("database", True):
            db_path = resolve_path(self.config.get("database", {}).get("path", "./data/news.db"))
            self.db_storage = SQLiteStorage(db_path=db_path)

        if output_cfg.get("json_file", True):
            json_dir = resolve_path(output_cfg.get("json_dir", "./output/news"))
            self.json_storage = JsonFileStorage(output_dir=json_dir)

        # 统计
        self.stats = {
            "total_received": 0,   # 总接收（含重复）
            "total_filtered_unreadable": 0,  # VIP/付费/不可读，抓取阶段丢弃
            "total_filtered_lang": 0,  # 语言过滤掉的数量
            "total_filtered_importance": 0,  # 低于重要性门槛丢弃的数量
            "total_duplicates": 0,  # 重复报道（已折叠）
            "total_repeat": 0,      # 轮询/重试再次取到已处理过的同一条
            "total_existing": 0,    # 通过去重但数据库已存在
            "total_new": 0,        # 通过本次去重检查的条数（跨运行重复也算）
            "total_stored": 0,     # 实际新写入存储的条数（跨运行也会判重）
            "total_multi_source": 0,  # 达到多平台验证的报道数
            "by_source": {},       # 各源实际新入库数
            "start_time": 0.0,
        }

        # 收集所有新增的消息（用于批量模式下的 AI 分析和 Excel 导出）
        self.collected_items: List[NewsItem] = []

        # 语言过滤配置
        filter_cfg = self.config.get("filter", {})
        self.lang_filter_enabled = filter_cfg.get("chinese_only", True)
        self.lang_threshold = filter_cfg.get("chinese_threshold", 0.3)
        self.unreadable_filter_enabled = filter_cfg.get("unreadable", True)

        # 是否执行利好分析（可由外部设置）
        self.with_analysis = True
        # LLM 分析失败时是否允许回退规则模式（complete 入口设为 False）
        self.allow_rules_fallback = True
        # 是否在 JSONL→Excel 输出重要性列（incomplete/significant 也保留）
        self.with_importance = True
        # 重要性门槛：低于该等级的消息在入库前丢弃（1=不过滤）
        self.importance_floor = 1
        # 按天 JSONL→Excel 的输出目录；None 时使用配置 output.jsonl_to_excel.output_dir
        self.read_output_dir: Optional[str] = None
        # 一次抓取可同时产出多个分类；None 时退化为单目录
        self.export_targets = None
        self.last_analysis_stats: dict = {}
        self.last_export_stats: dict = {}
        self.last_conversion_stats: dict = {}
        self.last_weight_stats: dict = {}
        self._realtime_weight_lock = asyncio.Lock()
        # 批量模式下把折叠落盘攒起来，处理完所有源再一次性写
        self._defer_folds = False
        self._pending_folds: dict = {}

    def _setup_logging(self):
        log_cfg = self.config.get("logging", {})
        setup_logger(
            level=log_cfg.get("level", "INFO"),
            log_file=resolve_path(log_cfg.get("file", "./logs/spider.log")),
            rotation=log_cfg.get("rotation", "10 MB"),
            retention=log_cfg.get("retention", "30 days"),
        )

    async def init(self):
        """初始化存储等"""
        if self.db_storage:
            await self.db_storage.init_db()
            await self._seed_dedup_from_db()
        logger.info("信号收集器初始化完成")

    async def _seed_dedup_from_db(self):
        """把最近窗口的已入库记录预热到去重索引，避免跨运行重复建 canonical。"""
        if not self.db_storage:
            return
        hours = max(1.0, self.dedup.window / 3600.0)
        # 批量窗口（上一交易日收盘 → 现在，周末可到 3 天）比去重窗口 48h 长。
        # 只预热 48h 的话，更老的稿子每轮都会被重新注册成"全新 canonical"
        # （folded_sources 为空、is_multi False）→ 折叠状态从零重建 →
        # 每轮都写库写 JSONL，folded_count 一路涨。预热要盖住整个抓取窗口。
        if self.is_batch_mode():
            try:
                batch_start, _ = self._get_batch_window()
                hours = max(hours, (time.time() - batch_start) / 3600.0 + 1.0)
            except Exception:
                pass
        rows = await self.db_storage.query_recent(
            hours=hours, limit=20000, min_importance=0
        )
        fuzzy = self.dedup.fuzzy
        self.dedup.fuzzy = False  # 预热只建精确索引，避免启动时 O(n²) 近似匹配
        try:
            for r in rows:
                item = NewsItem(
                    id=r["source_id"],
                    source=r["source"],
                    source_name=r["source_name"],
                    title=r["title"] or "",
                    content=r["content"] or "",
                    url=r["url"] or "",
                    publish_time=float(r["publish_time"] or 0),
                    fetch_time=float(r["fetch_time"] or 0),
                    importance=(int(r["importance"]) if r.get("importance") is not None else 2),
                    importance_reason=r.get("importance_reason") or "",
                    importance_band=r.get("importance_band") or "",
                    related_stocks=r.get("related_stocks") or [],
                    tags=r.get("tags") or [],
                    folded_sources=r.get("folded_sources") or [],
                    folded_count=int(r.get("folded_count") or 0),
                    is_multi_source=bool(r.get("is_multi")),
                    content_hash=r.get("content_hash") or "",
                )
                self.dedup.check(item)
        finally:
            self.dedup.fuzzy = fuzzy
        logger.info(f"[去重预热] 已加载最近 {hours:g} 小时 {len(rows)} 条入库记录")

    def setup_spiders(self):
        """根据配置创建爬虫实例"""
        sources_cfg = self.config.get("sources", {})
        fetch_cfg = self.config.get("fetch", {})

        for source_id, spider_cls in SPIDER_MAP.items():
            src_cfg = sources_cfg.get(source_id, {})
            if not src_cfg.get("enabled", False):
                logger.debug(f"数据源 [{source_id}] 未启用，跳过")
                continue

            spider = spider_cls(
                config=src_cfg,
                on_message=self.handle_message,
                http=HttpClient(
                    timeout=float(fetch_cfg.get("timeout", 15) or 15),
                    max_retries=int(fetch_cfg.get("max_retries", 3) or 3),
                ),
            )
            spider.default_interval = float(
                src_cfg.get("interval", fetch_cfg.get("interval", spider.default_interval))
                or spider.default_interval
            )
            self.spiders[source_id] = spider
            logger.info(f"已注册数据源: {spider.source_name} ({source_id})")

        if not self.spiders:
            logger.warning("没有启用任何数据源！")

    async def handle_message(self, item: NewsItem):
        """
        统一消息处理入口 - 每个爬虫的新消息都会回调到这里
        """
        self.stats["total_received"] += 1

        # VIP/付费/登录后可见/空内容：在去重和入库前直接丢弃
        if self.unreadable_filter_enabled:
            unreadable, reason = is_unreadable(item)
            if unreadable:
                self.stats["total_filtered_unreadable"] += 1
                logger.debug(
                    f"[不可读过滤] 跳过: {item.source_name} - {item.title[:30]}（{reason}）"
                )
                return

        # 清洗标题/内容，提升去重准确率
        cleaned_title = clean_text(item.title)
        cleaned_content = clean_text(item.content)
        if cleaned_title:
            item.title = cleaned_title
        if cleaned_content:
            item.content = cleaned_content
        # 重新计算 hash
        item.content_hash = item._calc_hash()

        # W-rubric 是唯一主判定：这里只做去重/入库占位，等全部新 canonical 收齐后
        # 在 start_batch 中批量评 W，再回填 importance（W0→1…W4→5；RED 单列）。
        item.importance_band = ""
        item.importance_reason = "待信息权重 W-rubric 判定（W0→1…W4→5；RED 单列）"

        # 语言过滤（只保留中文资讯）
        if self.lang_filter_enabled:
            if not is_news_chinese(item.title, item.content, self.lang_threshold):
                self.stats["total_filtered_lang"] += 1
                logger.debug(f"[语言过滤] 跳过非中文资讯: {item.source_name} - {item.title[:30]}")
                return

        # 去重检查：重复报道折叠到首次收录的那条上（多平台验证）
        canonical = self.dedup.check(item)
        if canonical is not None:
            if self.dedup.last_repeat:
                # 轮询/重试时再次取到已处理过的同一份稿
                self.stats["total_repeat"] += 1
                logger.debug(f"[去重] 已处理过的重复稿，跳过: {item.source_name} - {item.title[:30]}")
                return
            self.stats["total_duplicates"] += 1
            if self.fold_enabled:
                await self._fold_duplicate(canonical, item)
            else:
                logger.debug(f"[去重] 跳过重复消息: {item.source_name} - {item.title[:30]}")
            return

        # 通过本次去重检查的条数（注意：跨运行重复的稿子也会走到这里）
        self.stats["total_new"] += 1

        # 批量模式（run_mode=batch，日常 run_complete/run_significant）先入库占位，
        # 等全部 canonical 收齐后统一评 W 并回填；实时模式逐条评 W、入库前即定 importance。
        if not self.is_batch_mode():
            await self._apply_w_rubric_single(item)

        # 存储
        stored = False
        db_failed = False
        db_saved = False
        if self.db_storage:
            try:
                db_saved = await self.db_storage.save(item)
            except Exception as e:
                db_failed = True
                logger.error(
                    f"[存储] 数据库写入失败，降级写 JSONL: "
                    f"{item.source} / {item.id}: {e}"
                )
                db_saved = False
            if not db_saved and not db_failed:
                # 数据库已有同一 source+id：不要再去 JSONL 追加一条
                self.stats["total_existing"] += 1
                logger.debug(
                    f"[存储] 数据库已存在，跳过 JSONL: "
                    f"{item.source} / {item.id}"
                )
                return
            if db_saved:
                stored = True

        if self.json_storage:
            json_saved = await self.json_storage.save(item)
            if json_saved:
                stored = True
            elif db_saved:
                logger.error(
                    f"[存储] 数据库已写入但 JSONL 写入失败: "
                    f"{item.source} / {item.id}"
                )

        # 没配任何存储时，仍然按"新增"处理，保证控制台/分析有数据
        if not self.db_storage and not self.json_storage:
            stored = True

        if not stored:
            if db_failed:
                logger.error(
                    f"[存储] 数据库与 JSONL 均写入失败，丢弃: "
                    f"{item.source} / {item.id}"
                )
            logger.debug(f"[存储] 已存在于数据库/JSONL，跳过: {item.source_name} - {item.title[:30]}")
            return

        # 只有真正新写入的才计入"实际入库"，避免重复跑时日志虚高
        self.stats["total_stored"] += 1
        self.stats["by_source"][item.source] = self.stats["by_source"].get(item.source, 0) + 1
        self.collected_items.append(item)

        # 控制台输出
        output_cfg = self.config.get("output", {})
        if output_cfg.get("console", True) and not self.is_batch_mode():
            self._print_news(item)

    async def _fold_duplicate(self, canonical: NewsItem, duplicate: NewsItem) -> bool:
        """
        把重复收录的报道折叠到首次收录的那条（canonical）上。

        - 记录重复来源、链接、发布时间，便于回溯原文
        - 覆盖到 ≥2 个平台时，标记为"多平台验证[M]"
        - 同步更新数据库行与当天 JSONL 行
        """
        if canonical is duplicate:
            return False

        # 同平台同一条：重跑时又碰到自己，什么都不用做（旧逻辑会每跑一次 +1）
        if (duplicate.source == canonical.source and duplicate.id
                and duplicate.id == canonical.id):
            return False

        entry = {
            "id": duplicate.id,
            "source": duplicate.source,
            "source_name": duplicate.source_name,
            "url": duplicate.url,
            "publish_time": duplicate.publish_time,
            "title": duplicate.title,
        }

        # 同一平台的同一篇只记一次；已经在列表里 → 这次是重跑，直接 no-op。
        # （旧逻辑在这里 +1，导致每跑一次 folded_count 就膨胀——幂等性修复）
        for f in canonical.folded_sources:
            same_item = (
                (bool(entry["id"]) and f.get("id") == entry["id"])
                or (f.get("url") or f.get("title")) == (entry["url"] or entry["title"])
            )
            if f.get("source") == entry["source"] and same_item:
                return False

        canonical.folded_count += 1
        if len(canonical.folded_sources) >= self.max_folded:
            logger.debug(f"[折叠] 已达上限 {self.max_folded} 条，忽略: {duplicate.source_name}")
            await self._persist_fold(canonical)
            return False

        canonical.folded_sources.append(entry)

        platforms = {canonical.source} | {
            f.get("source") for f in canonical.folded_sources if f.get("source")
        }
        was_multi = canonical.is_multi_source
        canonical.is_multi_source = len(platforms) >= 2

        if canonical.is_multi_source and not was_multi:
            self.stats["total_multi_source"] += 1
            logger.info(
                f"[多平台验证] [M] {canonical.source_name} + {duplicate.source_name}: "
                f"{canonical.title[:40]}"
            )

        # 持久化
        await self._persist_fold(canonical)
        return True

    async def _persist_fold(self, canonical: NewsItem):
        """把折叠结果（重复来源、多平台标记、计数）同步到数据库与当天 JSONL"""
        if self._defer_folds:
            # 批量模式：一天的文件要整读整写，1699 次折叠就重写 1699 次。
            # 先在内存里攒着，处理完所有源在一次 flush 里落盘。
            self._pending_folds[id(canonical)] = canonical
            return
        if self.db_storage:
            await self.db_storage.update_fold(canonical)
        if self.json_storage:
            self.json_storage.update_item(canonical)

    async def _flush_folds(self):
        """把攒下来的折叠结果一次写到数据库与 JSONL。"""
        if not self._pending_folds:
            return
        items = list(self._pending_folds.values())
        self._pending_folds.clear()
        if self.db_storage:
            await self.db_storage.update_fold_batch(items)
        if self.json_storage:
            self.json_storage.update_items_batch(items)

    def _print_news(self, item: NewsItem):
        """控制台打印新闻摘要"""
        if is_red_item(item):
            stars = "红旗"
        elif 1 <= int(item.importance or 0) <= 5:
            stars = "★" * int(item.importance) + "☆" * (5 - int(item.importance))
        else:
            stars = "?"
        # 批量窗口会跨自然日（周五 15:00 → 周日），只打印 HH:MM:SS 无法区分
        # 这条稿子属于哪一天，因此这里带上月-日。
        ts = item.publish_datetime.strftime("%m-%d %H:%M:%S") if item.publish_time else "?"
        source_tag = f"[{item.source_name}]"
        title = item.title or item.content[:60]

        # 重要消息加粗显示
        if is_red_item(item) or item.importance >= 4:
            # 红色/高亮
            logger.opt(colors=True).info(
                f"<red>{source_tag:<8}</red> {ts} {stars} <red><b>{title}</b></red>"
            )
        elif item.importance >= 3:
            # 黄色
            logger.opt(colors=True).info(
                f"<yellow>{source_tag:<8}</yellow> {ts} {stars} {title}"
            )
        else:
            logger.info(f"{source_tag:<8} {ts} {stars} {title}")

    def is_batch_mode(self) -> bool:
        """判断是否为批量抓取模式"""
        # 优先看顶层 run_mode 配置
        run_mode = self.config.get("run_mode", "").lower()
        if run_mode == "batch":
            return True
        if run_mode in ("realtime", "continuous", "daemon"):
            return False
        # 兜底：看 batch.enabled
        batch_cfg = self.config.get("batch", {})
        return bool(batch_cfg.get("enabled", False))

    def _get_batch_window(self) -> Tuple[float, float]:
        """计算批量抓取的时间窗口。

        逻辑说明：
        - 工作日（周一~周五）：上一交易日收盘 ~ 今日开盘（保持原行为）
        - 周末（周六、周日）：上一个交易日（周五）收盘 ~ 现在
          （因为周末股市不开盘，但财经新闻仍在产出，需覆盖整个周末）
        """
        batch_cfg = self.config.get("batch", {})
        close_time = batch_cfg.get("close_time", "15:00")
        open_time = batch_cfg.get("open_time", "09:30")
        now = datetime.now(CST)
        for year in (now.year, now.year + 1):
            info = calendar_info(year)
            if info["status"] != "official":
                logger.warning(
                    f"[交易日历] {year} 年状态={info['status']}，来源：{info['source'] or '无'}"
                )
        return calc_batch_window(
            close_time=close_time, open_time=open_time,
            include_weekend=True,  # ✅ 周末不跳过，而是扩展到从周五收盘到当前
            non_trading_days=load_non_trading_days(),
        )

    async def start(self):
        """启动所有爬虫（自动判断模式）"""
        if self.is_batch_mode():
            await self.start_batch(with_analysis=self.with_analysis)
        else:
            await self.start_realtime()

    async def start_realtime(self):
        """启动持续运行模式（轮询 + WebSocket 实时推送）"""
        if self._running:
            logger.warning("收集器已在运行中")
            return

        self._running = True
        self.stats["start_time"] = time.time()

        logger.info("=" * 60)
        logger.info("股票交易信号收集系统启动（持续模式）")
        logger.info(f"启用数据源: {len(self.spiders)} 个")
        logger.info("=" * 60)

        # 启动各爬虫
        tasks = []
        for source_id, spider in self.spiders.items():
            src_cfg = self.config.get("sources", {}).get(source_id, {})
            mode = src_cfg.get("mode", "polling")

            if mode == "websocket" and hasattr(spider, "start_realtime"):
                # WebSocket 实时模式
                tasks.append(spider.start_realtime())
            else:
                # HTTP 轮询模式
                interval = src_cfg.get("interval", spider.default_interval)
                tasks.append(spider.start_polling(interval))

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
            # start_polling/start_realtime 只负责创建后台 task，gather 会立刻结束；
            # 这里必须保持入口常驻，否则 asyncio.run 会取消所有抓取 task。
            await asyncio.Event().wait()
        else:
            logger.warning("没有启用的数据源，持续模式退出")

    async def start_batch(self, with_analysis: bool = True):
        """
        批量模式：抓取指定时间窗口内的所有消息，完成后退出。

        参数:
            with_analysis: 是否执行利好分析（True=完整版，False=仅抓取版）

        流程：
        1. 计算时间窗口（上一交易日收盘 ~ 今日开盘）
        2. 逐个爬虫批量抓取范围内的消息
        3. 统一去重、存储、打印
        4. 利好分析（可选，with_analysis=True 时执行）
        5. 输出统计汇总后结束
        """
        if self._running:
            logger.warning("收集器已在运行中")
            return

        self._running = True
        self.stats["start_time"] = time.time()
        self.last_analysis_stats = {}
        self.last_export_stats = {}
        self.last_conversion_stats = {}
        self.last_weight_stats = {}

        # 计算时间窗口
        start_time, end_time = self._get_batch_window()
        batch_cfg = self.config.get("batch", {})
        max_pages = batch_cfg.get("max_pages", 20)
        window_days = iter_window_days(start_time, end_time)

        logger.info("=" * 60)
        logger.info("股票交易信号收集系统启动（批量模式）")
        logger.info(f"时间窗口: {format_ts(start_time)} ~ {format_ts(end_time)}")
        logger.info(
            f"窗口覆盖日期: {window_days[0]} ~ {window_days[-1]}"
            f"（{len(window_days)} 个自然日，逐日回补）"
        )
        logger.info(f"启用数据源: {len(self.spiders)} 个")
        logger.info(f"单源最大翻页: {max_pages}")
        logger.info("=" * 60)

        # 每天最多检查一次交易所官方休市安排；只提示，不自动改表
        try:
            cal = await asyncio.to_thread(check_official_update_cached)
            if cal.get("needs_update"):
                logger.warning(
                    f"[交易日历] 交易所已发布 {cal.get('latest_year')} 年安排，"
                    f"当前内置表状态={cal.get('status')}，请更新 utils/exchange_calendar.py"
                )
            elif cal.get("ok"):
                logger.info(f"[交易日历] 官方检查通过：最新年度 {cal.get('latest_year')}")
            else:
                logger.debug(f"[交易日历] 官方检查失败：{cal.get('error')}")
        except Exception as e:
            logger.debug(f"[交易日历] 官方检查异常：{e}")

        # 并行抓取所有数据源（纯网络等待），抓完再按原顺序逐源处理。
        # 串行时要 76 秒，6 个源并发后只剩最慢的那一个（约 21 秒）。
        async def _fetch_source(source_id: str, spider):
            src_cfg = self.config.get("sources", {}).get(source_id, {})
            src_max_pages = int(src_cfg.get("max_pages", max_pages) or max_pages)
            logger.info(
                f"[{spider.source_name}] 开始批量抓取"
                f"（窗口 {format_ts(start_time)} ~ {format_ts(end_time)}，"
                f"最多 {src_max_pages} 页）..."
            )
            return await spider.fetch_range(start_time, end_time, src_max_pages)

        self._defer_folds = True
        source_ids = list(self.spiders)
        fetched = await asyncio.gather(
            *(_fetch_source(sid, self.spiders[sid]) for sid in source_ids),
            return_exceptions=True,
        )

        # 全源汇总后按「内容完整度」降序处理：同一事件的重复里最完整的那篇先登记，
        # 它就是 canonical（折叠时被保留的那篇）。旧逻辑按源顺序 + 时间正序，
        # 谁先被扫到谁当 canonical——往往是最短的一条（如 43 字的快讯）。
        entries: list = []
        for source_id, outcome in zip(source_ids, fetched):
            spider = self.spiders[source_id]
            if isinstance(outcome, BaseException):
                logger.error(f"[{spider.source_name}] 批量抓取失败: {outcome}")
                continue
            if outcome:
                times = [i.publish_time for i in outcome if i.publish_time]
                span = (
                    f"{format_ts(min(times))} ~ {format_ts(max(times))}" if times else "无"
                )
            else:
                span = "无"
            logger.info(
                f"[{spider.source_name}] 抓取完成：抓取到 {len(outcome)} 条（{span}）"
            )
            entries.extend(outcome)

        entries.sort(key=lambda it: -(len(it.content or "") + len(it.title or "")))
        for item in entries:
            await self.handle_message(item)

        # 折叠结果一次性落盘：1699 次折叠 → 1 次整文件重写
        await self._flush_folds()
        self._defer_folds = False

        # W-rubric：所有新 canonical 先评 W，再映射 importance；旧 rubric 只在 W 不可用时 fallback
        if self.collected_items:
            await self._apply_information_weight_rubric()

        # 利好公司分析（仅完整版执行）
        analysis_ok = True
        weight_aborted = bool((self.last_weight_stats or {}).get("aborted"))
        weight_abort_reason = str((self.last_weight_stats or {}).get("aborted_reason", ""))
        if with_analysis and self.collected_items and weight_aborted:
            logger.warning(
                f"[利好分析] W 评分已提前中止（{weight_abort_reason}）；跳过本次利好分析"
                "（共用 LLM 端点/配额），保留已入库数据并继续导出全量报表"
            )
            analysis_ok = False
        elif with_analysis and self.collected_items:
            try:
                analysis_ok = await self._analyze_benefits()
            except Exception as e:
                logger.error(f"[利好分析] 分析失败: {e}")
                analysis_ok = False
        elif with_analysis:
            logger.info(
                "[利好分析] 本次实际新入库 0 条，跳过 LLM；"
                "如需分析历史窗口，请使用 --reanalyze-hours N"
            )

        # 生成 Excel 报表（利好分析版，仅完整版执行）
        if with_analysis and not analysis_ok:
            logger.error("[Excel导出] 利好分析失败，跳过报表导出，避免覆盖已有完整报表")
        elif with_analysis:
            excel_cfg = self.config.get("output", {}).get("excel", {})
            if excel_cfg.get("enabled", True) and self.collected_items:
                try:
                    self._export_excel(excel_cfg)
                except Exception as e:
                    logger.error(f"[Excel导出] 生成报表失败: {e}")
            elif excel_cfg.get("enabled", True):
                logger.info("[Excel导出] 本次无新增利好分析结果，跳过 LLM 报表")

        # 转换 JSONL 为 Excel（原始数据完整版）
        jsonl_convert_cfg = self.config.get("output", {}).get("jsonl_to_excel", {})
        if jsonl_convert_cfg.get("enabled", True):
            try:
                self._convert_jsonl_to_excel(
                    jsonl_convert_cfg, start_time=start_time, end_time=end_time
                )
            except Exception as e:
                logger.error(f"[JSONL转换] 转换失败: {e}")

        self._cleanup_artifacts()

        # 输出汇总
        elapsed = time.time() - self.stats["start_time"]
        logger.info("=" * 60)
        logger.info(f"批量抓取完成，耗时 {elapsed:.1f} 秒")
        logger.info(f"[漏斗][抓取] 总接收 {self.stats['total_received']} 条")
        if self.lang_filter_enabled:
            logger.info(f"  ├─ 语言过滤 -{self.stats['total_filtered_lang']} 条")
        if self.unreadable_filter_enabled:
            logger.info(f"  ├─ VIP/不可读过滤 -{self.stats['total_filtered_unreadable']} 条")
        if self.importance_floor > 1:
            logger.info(
                f"  ├─ 重要性过滤 -{self.stats['total_filtered_importance']} 条"
                f"（门槛 ≥{self.importance_floor} 星）"
            )
        logger.info(
            f"  ├─ 重复折叠 -{self.stats['total_duplicates']} 条"
            f"（多平台验证 {self.stats['total_multi_source']} 条）"
        )
        logger.info(f"  ├─ 轮询重复跳过 -{self.stats['total_repeat']} 条")
        logger.info(f"  ├─ 去重通过（新 canonical） {self.stats['total_new']} 条")
        logger.info(f"  ├─ 其中数据库已存在 -{self.stats['total_existing']} 条")
        logger.info(f"  └─ 实际新入库 {self.stats['total_stored']} 条")
        logger.info(f"[漏斗][抓取] 各源实际入库: {self.stats['by_source']}")
        if self.last_analysis_stats:
            s = self.last_analysis_stats
            logger.info(
                f"[漏斗][LLM] 候选 {s.get('candidates', 0)} → "
                f"重要性过滤 -{s.get('skipped_importance', 0)} → "
                f"缓存 {s.get('cache_hits', 0)} → 发送 {s.get('sent', 0)} → "
                f"匹配 {s.get('matched', 0)}（有公司 {s.get('with_benefit', 0)} / "
                f"空 {s.get('empty_benefit', 0)}）→ 未匹配 {s.get('missing', 0)}"
            )
        if self.last_export_stats:
            s = self.last_export_stats
            logger.info(
                f"[漏斗][Excel] 输入 {s.get('input', 0)} → "
                f"板块 -{s.get('removed_stock', 0)} → "
                f"无利好 -{s.get('removed_no_benefit', 0)} → "
                f"金融 -{s.get('removed_finance', 0)} → "
                f"大市值 -{s.get('removed_large_cap', 0)} → "
                f"星级 -{s.get('removed_low_star', 0)} → "
                f"重复 -{s.get('removed_duplicate_benefit', 0)} → "
                f"输出 {s.get('final', 0)}"
            )
        for name, s in self.last_conversion_stats.items():
            logger.info(
                f"[漏斗][产物] {name}: {s.get('records', 0)} 条 → {s.get('output_dir', '')}"
            )
        logger.info("=" * 60)

        self._running = False
        # 复用连接要显式关掉，否则 aiosqlite 的后台线程在事件循环结束后还会报错
        close_db = getattr(self.db_storage, "close", None)
        if close_db is not None:
            await close_db()

    async def _analyze_benefits(self):
        """分析利好公司（支持 rules 规则模式和 llm AI 模式）"""
        benefit_cfg = self.config.get("benefit_analysis", {})
        mode = benefit_cfg.get("mode", "rules")
        min_importance = benefit_cfg.get("min_importance", 1)
        max_companies = benefit_cfg.get("max_companies", 5)

        # 筛选需要分析的资讯
        items_to_analyze = [
            item for item in self.collected_items
            if item.importance >= min_importance
        ]

        if not items_to_analyze:
            logger.info("[利好分析] 没有需要分析的资讯")
            return True

        if mode == "rules":
            self._analyze_benefits_rules(items_to_analyze, max_companies)
            return True
        elif mode == "llm":
            llm_cfg = self.config.get("llm", {})
            llm_cfg = dict(llm_cfg)
            llm_cfg.setdefault(
                "prompt_file",
                self.config.get("benefit_analysis", {}).get(
                    "prompt_file", "prompts/finance_news_analyst.md"
                ),
            )
            ok = await self._analyze_benefits_llm(items_to_analyze, llm_cfg)
            if not ok:
                if self.allow_rules_fallback:
                    logger.info("[利好分析] LLM 模式不可用，自动回退到规则模式")
                    self._analyze_benefits_rules(items_to_analyze, max_companies)
                    return True
                else:
                    logger.error("[利好分析] LLM 分析失败，且当前入口已禁用规则回退")
                    return False
            return True
        else:
            logger.warning(f"[利好分析] 未知模式: {mode}，跳过分析")
            return False

    def _analyze_benefits_rules(self, items: list, max_companies: int):
        """基于关键词规则的利好公司分析（快速、无需API）"""
        from utils.rules_benefit import RulesBenefitAnalyzer

        logger.info(f"[利好分析] 规则模式，待分析 {len(items)} 条...")

        analyzer = RulesBenefitAnalyzer(max_results=max_companies)
        count = 0

        for item in items:
            if item.benefit_stocks:
                continue
            benefits = analyzer.analyze(item.title, item.content, item.related_stocks)
            if benefits:
                item.benefit_stocks = benefits
                count += 1

        logger.info(f"[利好分析] 完成，{count} 条资讯匹配到利好公司")

    async def _analyze_benefits_llm(self, items: list, llm_cfg: dict) -> bool:
        """
        使用 LLM 批量分析利好公司。

        返回: True = LLM 分析成功；False = 不可用/失败，调用方应回退规则模式
        """
        from utils.llm_client import LLMClient
        from utils.benefit_analyzer import BenefitAnalyzer

        # 检查开关
        if not llm_cfg.get("enabled", True):
            logger.warning("[利好分析] llm.enabled 为 False")
            return False

        # 检查 API key
        from utils.llm_client import resolve_api_key_with_source

        api_key, key_source = resolve_api_key_with_source(llm_cfg)
        if not api_key:
            logger.warning("[利好分析] LLM 模式未配置 API Key")
            return False

        base_url = str(llm_cfg.get("base_url") or "")
        logger.info(f"[利好分析] API Key 来源: {key_source or '未知'}")
        if "token-plan" in base_url.lower() and key_source == "DASHSCOPE_API_KEY":
            logger.warning(
                "[利好分析] 当前端点是 Token Plan，但用的是 DASHSCOPE_API_KEY；"
                "两者不通用，401 时请设置 QWEN_TOKEN_PLAN_API_KEY"
            )

        model = llm_cfg.get("model", "claude-sonnet-5")
        provider = llm_cfg.get("provider", "anthropic")
        llm_cfg["results_dir"] = resolve_path(
            llm_cfg.get("results_dir", "output/complete")
        )
        logger.info(f"[利好分析] LLM 模式（{provider}/{model}），待分析 {len(items)} 条...")

        llm = LLMClient(
            api_key=api_key,
            base_url=llm_cfg.get("base_url", ""),
            model=model,
            provider=provider,
            max_tokens=int(llm_cfg.get("max_tokens", 8000)),
            extra_body=llm_cfg.get("extra_body") or None,
            pricing=llm_cfg.get("pricing") or None,
            max_retries=int(llm_cfg.get("max_retries", 1) or 0),
            timeout=float(llm_cfg.get("timeout", 120) or 120),
        )

        analyzer = BenefitAnalyzer(llm, config=llm_cfg)
        try:
            analyzed = await analyzer.analyze_items(items)
            self.last_analysis_stats = dict(analyzer.last_stats)
        except Exception as e:
            logger.error(f"[利好分析] LLM 分析异常: {e}")
            return False

        logger.info(f"[利好分析] 完成，共分析 {analyzed} 条资讯")
        stats = self.last_analysis_stats or {}
        if stats.get("llm_calls"):
            logger.info(
                f"[利好分析] LLM 用量：调用 {stats.get('llm_calls')} 次，"
                f"输入 {stats.get('prompt_tokens', 0)} tokens，"
                f"输出 {stats.get('completion_tokens', 0)} tokens，"
                f"估算成本 {stats.get('estimated_cost', 0)}"
            )
        if analyzed == 0 and stats.get("cache_hits", 0) == 0 and stats.get("sent", 0) > 0:
            logger.warning("[利好分析] LLM 未返回任何结果")
            return False
        return True

    async def _analyze_information_weight_shadow(
        self, all_items: bool = True, items=None, quiet: bool = False
    ) -> dict:
        """读 information_weight 配置，调用 LLM 给资讯打 W；Rubric 模式全量评分。"""
        cfg = self.config.get("information_weight") or {}
        target_items = list(self.collected_items) if items is None else list(items)
        if not cfg.get("enabled", False) or not target_items:
            return {}
        try:
            from utils.information_weight_shadow import InformationWeightShadow
            from utils.llm_client import LLMClient, resolve_api_key_with_source

            llm_cfg = dict(self.config.get("llm") or {})
            api_key, _ = resolve_api_key_with_source(llm_cfg)
            if not api_key:
                logger.warning("[W-rubric] 未配置 LLM API Key，跳过 W 评分")
                return {}
            client = LLMClient(
                api_key=api_key,
                base_url=llm_cfg.get("base_url", ""),
                model=llm_cfg.get("model", "qwen4-max"),
                provider=llm_cfg.get("provider", "openai"),
                max_tokens=int(cfg.get("max_tokens", 4000)),
                temperature=float(cfg.get("temperature", 0.0)),
                extra_body=llm_cfg.get("extra_body") or None,
                pricing=llm_cfg.get("pricing") or None,
                max_retries=int(cfg.get("max_retries", 0) or 0),
                timeout=float(cfg.get("timeout", 90) or 90),
            )
            run_cfg = dict(cfg)
            run_cfg["results_dir"] = resolve_path(
                cfg.get("results_dir", "./output/information_weight")
            )
            analyzer = InformationWeightShadow(client, run_cfg)
            stats = await analyzer.analyze_items(target_items, all_items=all_items)
            self.last_weight_stats = stats
            if not quiet:
                logger.info(
                    f"[W-rubric] 候选 {stats.get('candidates', 0)} → "
                    f"发送 {stats.get('sent', 0)} → 命中 {stats.get('matched', 0)} "
                    f"（缓存 {stats.get('cache_hits', 0)}）"
                    f"→ 报告 {stats.get('report_file', '（无新增）')}"
                )
                if stats.get("aborted"):
                    logger.warning(
                        f"[W-rubric] 评分提前中止（{stats.get('aborted_reason')}）："
                        f"尝试 {stats.get('attempted_batches', 0)}/{stats.get('batches', 0)} 批，"
                        f"成功 {stats.get('matched', 0)} 条；其余将回退旧规则"
                    )
            return stats
        except Exception as e:
            logger.warning(f"[W-rubric] W 评分异常（将回退旧规则）: {e}")
            return {}

    def _fallback_legacy_rubric(self, items):
        """仅当 W 不可用/失败时兜底：旧 type5-v1.5 规则（不加载旧语义校准）。"""
        for item in items:
            try:
                decision = rubric_classify(item.title, item.content)
                item.importance = int(decision.level)
                item.importance_reason = (
                    f"LEGACY fallback rubric_v1 {decision.rule}：{decision.reason}"
                )
            except Exception as e:
                item.importance = int(getattr(item, "importance", 2) or 2)
                item.importance_reason = f"LEGACY fallback 失败，保留源字段: {e}"
            item.importance_band = LEGACY_BAND
        logger.warning(f"[W-rubric] W 缺失/失败 {len(items)} 条，已用旧规则 fallback")

    def _map_w_band_to_item(self, item) -> bool:
        """把一个已评分 item 的 W 档映射为 importance；成功返回 True。"""
        band = str(getattr(item, "info_weight_band", "") or "").upper()
        if band == RED_BAND:
            item.importance = 0
            item.importance_band = RED_BAND
            item.importance_reason = (
                f"W-rubric RED 红旗：{getattr(item, 'info_weight_reason', '')}"
            )
            return True
        if band in BAND_TO_IMPORTANCE:
            item.importance = map_w_band_to_importance(band)
            item.importance_band = band
            item.importance_reason = (
                f"W-rubric {band} → {item.importance}星："
                f"{getattr(item, 'info_weight_reason', '')}"
            )
            return True
        return False

    async def _apply_w_rubric_single(self, item: NewsItem):
        """实时模式：入库前逐条评 W、映射 importance；W 不可用则旧规则 fallback。"""
        cfg = self.config.get("information_weight") or {}
        if cfg.get("enabled", False):
            try:
                async with self._realtime_weight_lock:
                    await self._analyze_information_weight_shadow(
                        all_items=True, items=[item], quiet=True
                    )
            except Exception as e:
                logger.warning(f"[W-rubric] 实时 W 评分异常（回退旧规则）: {e}")
        if not self._map_w_band_to_item(item):
            self._fallback_legacy_rubric([item])

    async def _apply_information_weight_rubric(self):
        """把新 canonical 资讯标为 W-rubric：W0→1…W4→5；RED 独立置前；旧规则仅 fallback。"""
        items = list(self.collected_items)
        if not items:
            return
        cfg = self.config.get("information_weight") or {}
        if cfg.get("enabled", False):
            await self._analyze_information_weight_shadow(all_items=True)

        mapped = sum(1 for item in items if self._map_w_band_to_item(item))

        missing = [x for x in items if not getattr(x, "importance_band", "")]
        if missing:
            self._fallback_legacy_rubric(missing)

        await self._persist_information_weights(items)

        # 保留 importance_floor 的旧语义：W 映射后过滤本轮分析/报表集合（RED 豁免）。
        if self.importance_floor > 1:
            kept = []
            for item in items:
                if is_red_item(item) or int(getattr(item, "importance", 0) or 0) >= self.importance_floor:
                    kept.append(item)
                else:
                    self.stats["total_filtered_importance"] += 1
            self.collected_items = kept

        logger.info(
            f"[W-rubric] 完成 {len(items)} 条：W映射 {mapped}，"
            f"旧规则fallback {len(missing)}；映射后保留 {len(self.collected_items)} 条"
        )
        if (self.config.get("output") or {}).get("console", True):
            for item in self.collected_items:
                self._print_news(item)

    async def _persist_information_weights(self, items=None):
        """把 W-rubric 的 importance/档位/W 写回 SQLite 与 JSONL。"""
        items = list(self.collected_items) if items is None else list(items)
        items = [
            x for x in items
            if getattr(x, "importance_band", "") or getattr(x, "info_weight_band", "")
        ]
        if not items:
            return
        if self.db_storage:
            try:
                await self.db_storage.update_information_weights(items)
            except Exception as e:
                logger.warning(f"[W-rubric] SQLite 写回失败（不影响主流程）: {e}")
        if self.json_storage:
            try:
                self.json_storage.update_items_batch(items)
            except Exception as e:
                logger.warning(f"[W-rubric] JSONL 写回失败（不影响主流程）: {e}")

    def _export_excel(self, excel_cfg: dict):
        """导出 Excel 报表"""
        from utils.excel_exporter import export_to_excel
        from datetime import datetime

        logger.info("[Excel导出] 正在生成报表...")

        publish_times = [
            item.publish_time for item in self.collected_items if item.publish_time
        ]
        if publish_times:
            data_date = datetime.fromtimestamp(max(publish_times), CST).strftime("%Y%m%d")
        else:
            data_date = datetime.now(CST).strftime("%Y%m%d")
        filename = excel_cfg.get("filename") or f"news_{data_date}_processed.xlsx"
        raw_filename = f"news_{data_date}_raw.xlsx"
        processed_dir = Path(resolve_path(excel_cfg.get("output_dir", "./output/complete/processed")))
        raw_dir = Path(resolve_path(excel_cfg.get("raw_output_dir", "./output/complete/raw")))
        processed_dir.mkdir(parents=True, exist_ok=True)
        raw_dir.mkdir(parents=True, exist_ok=True)

        export_stats = {}
        filepath = export_to_excel(
            self.collected_items,
            output_path=str(processed_dir),
            filename=filename,
            min_star=excel_cfg.get("min_star", 4),
            raw_filename=raw_filename,
            raw_output_path=str(raw_dir),
            stats_out=export_stats,
            filter_cfg=self.config.get("filter", {}),
        )
        self.last_export_stats = export_stats

        if filepath:
            logger.info(f"[Excel导出] 报表已保存到: {filepath}")
        else:
            logger.info(
                "[Excel导出] 过滤后无满足条件的利好数据，"
                f"跳过 processed；本次输入 {export_stats.get('input', 0)} 条"
            )

    def _convert_jsonl_to_excel(self, cfg: dict,
                                start_time: Optional[float] = None,
                                end_time: Optional[float] = None):
        """将 JSONL 文件转换为排版得当的 Excel 文件"""
        from utils.jsonl_to_excel import convert_jsonl_files

        # 获取输入输出目录
        input_dir = resolve_path(cfg.get("input_dir", "output/news"))
        targets = self.export_targets or [{
            "name": "default",
            "output_dir": self.read_output_dir or cfg.get("output_dir", "output/incomplete"),
            "include_importance": self.with_importance,
            "min_importance": self.importance_floor,
        }]

        # 批量模式只转换窗口覆盖的日期：之前写死 only_latest=True，会把
        # 周五、周六的文件全部漏掉，输出目录永远只剩"今天"那一份。
        dates = None
        if start_time is not None and end_time is not None:
            dates = [d.strftime("%Y%m%d") for d in iter_window_days(start_time, end_time)]

        # 变更驱动：窗口内 JSONL 与目标参数都没变时，产物必然与上一轮相同，
        # 跳过整轮重写（8 个 xlsx 重算约 1s）。输入一变（size/mtime）就照常重做。
        import hashlib as _hashlib
        import json as _json

        state_file = Path(input_dir).parent / ".export_state.json"
        sig = _hashlib.sha1()
        sig.update(_json.dumps({
            "dates": dates,
            "only_latest": bool(cfg.get("only_latest", False)),
            "targets": [
                [t.get("name"), t["output_dir"], bool(t["include_importance"]),
                 int(t["min_importance"]), t.get("suffix", "")]
                for t in targets
            ],
        }, sort_keys=True, ensure_ascii=False).encode("utf-8"))
        for jsonl_path in sorted(Path(input_dir).glob("news_*.jsonl")):
            try:
                st = jsonl_path.stat()
            except OSError:
                continue
            sig.update(f"|{jsonl_path.name}:{st.st_size}:{st.st_mtime_ns}".encode())
        signature = sig.hexdigest()
        try:
            prev = _json.loads(state_file.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
        if prev.get("signature") == signature:
            logger.info("[JSONL转换] 输入未变化（JSONL 与目标参数一致），跳过本轮导出")
            self.last_conversion_stats = prev.get("stats", {}) or {}
            return

        logger.info(f"[JSONL转换] 开始转换 {input_dir} 中窗口内的 JSONL 文件...")

        # 执行转换：同一次抓取可产出 complete / incomplete / significant 多个分类
        self.last_conversion_stats = {}
        for target in targets:
            output_dir = resolve_path(target["output_dir"])
            result = convert_jsonl_files(
                input_dir, output_dir,
                only_latest=bool(cfg.get("only_latest", False)),
                include_importance=bool(target["include_importance"]),
                min_importance=int(target["min_importance"]),
                dates=dates,
                start_ts=start_time,
                end_ts=end_time,
                filename_suffix=target.get("suffix", ""),
            )

            name = target.get("name", "default")
            self.last_conversion_stats[name] = {
                "files": result["total_files"],
                "records": result["total_records"],
                "output_dir": output_dir,
            }
            if result["total_files"] > 0:
                logger.info(
                    f"[JSONL转换] 分类={name} 完成："
                    f"{result['total_files']} 个文件，{result['total_records']} 条记录"
                )
                for detail in result.get("details", []):
                    logger.info(f"[JSONL转换]   {detail['file']} -> {detail['records']} 条")
                logger.info(f"[JSONL转换] 输出目录: {output_dir}")
            else:
                logger.warning(f"[JSONL转换] 分类={name} 窗口内未找到任何 JSONL 文件")

        try:
            state_file.write_text(_json.dumps({
                "signature": signature,
                "stats": self.last_conversion_stats,
            }, ensure_ascii=False), encoding="utf-8")
        except OSError as e:
            logger.debug(f"[JSONL转换] 写入导出状态失败: {e}")

    def _cleanup_artifacts(self):
        """按配置清理 _locked/_partial/.stale/.tmp 等运行产物。"""
        cfg = self.config.get("output", {}).get("cleanup", {}) or {}
        if not cfg.get("enabled", False):
            return
        from utils.cleanup_artifacts import cleanup

        result = cleanup(
            Path(resolve_path(cfg.get("dir", "./output"))),
            days=float(cfg.get("days", 7) or 7),
            apply=bool(cfg.get("apply", True)),
        )
        logger.info(
            f"[清理] 找到 {result['found']} 个，删除 {result['removed']} 个"
        )

    async def stop(self):
        """停止所有爬虫"""
        self._running = False
        logger.info("正在停止所有数据源...")
        for spider in self.spiders.values():
            try:
                await spider.stop()
            except Exception as e:
                logger.error(f"停止 {spider.source_name} 失败: {e}")

        elapsed = time.time() - self.stats["start_time"]
        logger.info("=" * 60)
        logger.info(f"运行时长: {elapsed:.1f} 秒")
        logger.info(f"总接收: {self.stats['total_received']} 条")
        logger.info(f"去重通过（含跨运行已存在）: {self.stats['total_new']} 条")
        logger.info(f"实际新入库: {self.stats['total_stored']} 条")
        if self.importance_floor > 1:
            logger.info(
                f"重要性过滤: {self.stats['total_filtered_importance']} 条"
                f"（保留 ≥{self.importance_floor} 星）"
            )
        logger.info(f"各源实际入库: {self.stats['by_source']}")
        logger.info("=" * 60)

    def print_stats(self):
        """打印当前统计"""
        elapsed = time.time() - self.stats["start_time"]
        logger.info(
            f"运行 {elapsed:.0f}s | 接收 {self.stats['total_received']} | "
            f"通过去重 {self.stats['total_new']} | 实际入库 {self.stats['total_stored']} | "
            f"折叠 {self.stats['total_duplicates']} | "
            f"多平台验证 {self.stats['total_multi_source']} | 去重缓存 {len(self.dedup)}"
        )


async def main():
    """入口函数"""
    import signal as sig

    collector = SignalCollector()
    await collector.init()
    collector.setup_spiders()

    # 批量模式：直接运行，完成后退出
    if collector.is_batch_mode():
        await collector.start_batch()
        return

    # 持续模式：事件循环 + 信号处理
    loop = asyncio.get_running_loop()

    stop_event = asyncio.Event()

    def _signal_handler():
        logger.info("收到退出信号，正在优雅停止...")
        stop_event.set()

    for sig_name in ("SIGINT", "SIGTERM"):
        try:
            loop.add_signal_handler(getattr(sig, sig_name), _signal_handler)
        except NotImplementedError:
            # Windows 不支持 add_signal_handler
            pass

    # 启动收集器
    main_task = asyncio.create_task(collector.start())

    # 定期打印统计
    async def _stats_loop():
        while not stop_event.is_set():
            await asyncio.sleep(60)  # 每分钟
            collector.print_stats()

    stats_task = asyncio.create_task(_stats_loop())

    # 等待停止
    try:
        await stop_event.wait()
    except KeyboardInterrupt:
        pass
    finally:
        stats_task.cancel()
        await collector.stop()
        main_task.cancel()
        try:
            await main_task
        except asyncio.CancelledError:
            pass


if __name__ == "__main__":
    asyncio.run(main())
