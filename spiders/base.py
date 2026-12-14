"""
爬虫基类 - 所有数据源爬虫继承此类
"""
import asyncio
from abc import ABC, abstractmethod
from typing import Callable, List, Optional

from loguru import logger

from models import NewsItem
from utils.http_client import HttpClient


class BaseSpider(ABC):
    """
    爬虫基类
    子类需实现:
      - source_id / source_name 属性
      - fetch() 方法：拉取最新消息并返回 NewsItem 列表
    可选实现:
      - start_realtime(): 启动实时推送（如 WebSocket）
      - stop(): 停止清理
    """

    source_id: str = "base"       # 英文标识
    source_name: str = "基础爬虫"   # 中文名称
    default_interval: float = 5.0  # 默认轮询间隔（秒）

    def __init__(self, config: Optional[dict] = None,
                 on_message: Optional[Callable[[NewsItem], None]] = None,
                 http: Optional[HttpClient] = None):
        self.config = config or {}
        self.on_message = on_message  # 新消息回调
        self.http = http or HttpClient()
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._last_id: str = ""       # 上次最新的消息ID，用于增量过滤

    @abstractmethod
    async def fetch(self) -> List[NewsItem]:
        """抓取最新一批消息，按时间倒序返回"""
        raise NotImplementedError

    # 无状态页码型接口可以一次并发预取多页；游标型接口保持 1（串行）
    page_parallel: int = 1

    async def fetch_range(
        self, start_time: float, end_time: float, max_pages: int = 20
    ) -> List[NewsItem]:
        """
        批量抓取指定时间范围内的消息（按时间倒序返回）。

        默认实现：通过翻页调用 fetch_page，直到最早一条早于 start_time
        或达到 max_pages。子类如果有原生按时间范围查询的 API，可以重写此方法优化。

        参数:
            start_time: 起始时间戳（秒，含）
            end_time: 结束时间戳（秒，含）
            max_pages: 最大翻页数量，防止无限循环

        返回:
            时间在 [start_time, end_time] 范围内的 NewsItem 列表，按时间倒序
        """
        all_items = []
        seen_ids = set()
        window = max(1, int(getattr(self, "page_parallel", 1) or 1))
        page = 1
        stop = False

        while page <= max_pages and not stop:
            pages = list(range(page, min(page + window - 1, max_pages) + 1))
            if len(pages) == 1:
                results = [await self._fetch_page(pages[0])]
            else:
                results = await asyncio.gather(
                    *(self._fetch_page(p) for p in pages), return_exceptions=True
                )
            for page_items in results:
                if isinstance(page_items, BaseException):
                    raise page_items
                if not page_items:
                    stop = True
                    break

                # 按时间倒序排列（确保排序正确）
                page_items.sort(key=lambda x: x.publish_time, reverse=True)

                # 检查本页是否已经完全早于 start_time
                oldest_time = page_items[-1].publish_time if page_items else 0
                if oldest_time and oldest_time < start_time:
                    # 本页有部分数据可能在范围内，过滤后加入
                    in_range = [
                        item for item in page_items
                        if item.publish_time and start_time <= item.publish_time <= end_time
                    ]
                    for item in in_range:
                        if item.id not in seen_ids:
                            seen_ids.add(item.id)
                            all_items.append(item)
                    stop = True
                    break

                # 本页全部在 end_time 之后（太新），跳过
                newest_time = page_items[0].publish_time if page_items else 0
                if newest_time and newest_time > end_time:
                    # 可能部分在范围内，过滤
                    in_range = [
                        item for item in page_items
                        if item.publish_time and start_time <= item.publish_time <= end_time
                    ]
                    for item in in_range:
                        if item.id not in seen_ids:
                            seen_ids.add(item.id)
                            all_items.append(item)
                    # 继续翻下一页（更旧的数据）
                    continue

                # 本页数据在范围内，全部加入
                for item in page_items:
                    if item.id not in seen_ids:
                        seen_ids.add(item.id)
                        # 再次确认时间范围
                        if item.publish_time and start_time <= item.publish_time <= end_time:
                            all_items.append(item)
            page = pages[-1] + 1

        # 最终按时间倒序
        all_items.sort(key=lambda x: x.publish_time, reverse=True)
        return all_items

    async def _fetch_page(self, page: int) -> List[NewsItem]:
        """
        抓取指定页的数据。默认实现直接调用 fetch()（仅第一页有效）。
        支持翻页的子类应重写此方法。
        """
        if page == 1:
            return await self.fetch()
        return []

    async def start_polling(self, interval: Optional[float] = None):
        """启动定时轮询模式"""
        interval = interval or self.default_interval
        self._running = True
        logger.info(f"[{self.source_name}] 启动轮询模式，间隔 {interval}s")

        async def _loop():
            # 首次执行先拉一次
            await self._poll_once()
            while self._running:
                try:
                    await asyncio.sleep(interval)
                    await self._poll_once()
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.error(f"[{self.source_name}] 轮询异常: {e}")
                    await asyncio.sleep(interval)

        self._task = asyncio.create_task(_loop())

    async def start_realtime(self):
        """
        启动实时推送模式（如 WebSocket）。
        默认退化为轮询模式，有实时能力的子类需重写。
        """
        logger.info(f"[{self.source_name}] 无原生实时模式，使用轮询替代")
        await self.start_polling()

    async def _poll_once(self):
        """单次轮询"""
        try:
            items = await self.fetch()
            new_items = self._filter_new(items)
            if new_items:
                logger.debug(f"[{self.source_name}] 抓到 {len(items)} 条，新增 {len(new_items)} 条")
                for item in reversed(new_items):  # 按时间正序回调
                    if self.on_message:
                        await self._safe_callback(item)
        except Exception as e:
            logger.warning(f"[{self.source_name}] 抓取失败: {e}")

    async def _safe_callback(self, item: NewsItem):
        """安全调用回调，捕获异常"""
        try:
            result = self.on_message(item)
            if asyncio.iscoroutine(result):
                await result
        except Exception as e:
            logger.error(f"[{self.source_name}] 消息回调异常: {e}")

    def _filter_new(self, items: List[NewsItem]) -> List[NewsItem]:
        """
        根据 last_id 过滤已经抓取过的消息。
        items 按时间倒序排列，找到 last_id 之前的都是新消息。
        """
        if not items:
            return []

        new_items = []
        for item in items:
            if item.id == self._last_id:
                break
            new_items.append(item)

        # 更新 last_id 为最新的
        if items and items[0].id:
            self._last_id = items[0].id

        return new_items

    async def stop(self):
        """停止爬虫"""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await self.http.close()
        logger.info(f"[{self.source_name}] 已停止")
