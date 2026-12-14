"""
格隆汇爬虫 (https://www.gelonghui.com)
- 直播频道快讯 (live-channels/{channel_id}/lives)
- 覆盖港股、A股、美股、国际、AI等频道

接口说明:
  GET https://www.gelonghui.com/api/live-channels/{channel_id}/lives
  参数: limit, page
  返回: {statusCode, message, totalCount, result: [{id, title, content, createTime, level, stockList, subjects, ...}]}
"""
import asyncio
import re
from typing import List, Optional

from loguru import logger

from models import NewsItem, Importance
from utils.importance import score_gelonghui
from utils.time_parser import parse_time
from .base import BaseSpider


class GelonghuiSpider(BaseSpider):
    """格隆汇爬虫"""

    source_id = "gelonghui"
    source_name = "格隆汇"
    default_interval = 10.0

    # 直播频道快讯接口
    LIVE_API = "https://www.gelonghui.com/api/live-channels/{channel}/lives"

    # 频道映射
    CHANNEL_MAP = {
        "popular": "热门",
        "all": "全部",
        "international": "国际",
        "ai": "AI",
        "HKStock": "港股",
    }

    DEFAULT_HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Referer": "https://www.gelonghui.com/live",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Origin": "https://www.gelonghui.com",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.channels = self.config.get("channels", ["popular"])
        self.min_importance = self.config.get("min_importance", 0)
        self.interval = self.config.get("interval", self.default_interval)
        # 历史回补走 all 频道：popular 接口会忽略 page/liveId，永远返回
        # 最新 50 条；all 频道支持 liveId 游标，能一直翻到窗口起点。
        self.history_channel = self.config.get("history_channel", "all")
        self._history_cursor: Optional[str] = None

    async def fetch(self) -> List[NewsItem]:
        items = []
        seen_ids = set()

        for ch in self.channels:
            try:
                ch_items = await self._fetch_channel(ch)
                for item in ch_items:
                    if item.id not in seen_ids:
                        seen_ids.add(item.id)
                        items.append(item)
            except Exception as e:
                logger.debug(f"[格隆汇] 频道 {ch} 抓取失败: {e}")

        items.sort(key=lambda x: x.publish_time, reverse=True)
        return items

    async def _fetch_page(self, page: int) -> List[NewsItem]:
        """分页抓取——格隆汇用 liveId（上一页最旧一条的 id）向过去翻页"""
        try:
            if page == 1:
                items = await self._fetch_channel(self.history_channel, limit=50)
            else:
                if not self._history_cursor:
                    return []
                previous_cursor = self._history_cursor
                items = await self._fetch_channel(
                    self.history_channel, limit=50, live_id=self._history_cursor
                )
        except Exception as e:
            logger.debug(f"[格隆汇] 第{page}页抓取失败: {e}")
            return []

        if items:
            # 接口按时间倒序返回，最后一条最旧，作为下一页的 liveId
            oldest = items[-1]
            raw_id = (oldest.raw_data or {}).get("id") or oldest.id.removeprefix("gelonghui_")
            self._history_cursor = str(raw_id) if raw_id else None
            # liveId 没有前进说明接口忽略了游标，直接停，避免重复请求
            if page > 1 and self._history_cursor == previous_cursor:
                return []

        items.sort(key=lambda x: x.publish_time, reverse=True)
        return items

    PAGE_LIMIT = 15
    PARALLEL_SEGMENTS = 16

    @staticmethod
    def _live_id(item: NewsItem) -> int:
        raw = str((item.raw_data or {}).get("id") or item.id or "")
        raw = raw.rsplit("_", 1)[-1]
        try:
            return int(raw)
        except ValueError:
            return 0

    async def fetch_range(self, start_time: float, end_time: float, max_pages: int = 20):
        """并行回补：先二分定位窗口起点的 liveId，再把 id 区间切成 K 段并发走游标。

        原实现只能顺着 liveId 一页页往前翻（75 页 × 0.16s ≈ 12 秒）。liveId 单调
        递减，所以可以按 id 区间切段并发拉取；结果按 id 去重再按时间过滤，
        与串行抓取等价。
        """
        limit = self.PAGE_LIMIT

        async def probe(cursor: int):
            try:
                return await self._fetch_channel(self.history_channel, limit=limit, live_id=str(cursor))
            except Exception as e:
                logger.debug(f"[格隆汇] liveId={cursor} 抓取失败: {e}")
                return []

        first = await self._fetch_channel(self.history_channel, limit=limit)
        if not first:
            return []
        latest = max((self._live_id(i) for i in first), default=0)
        if not latest:
            return []

        # 插值定位窗口起点的 liveId：id 与时间近似线性，先用第一页估速率，
        # 再用割线法逼近（纯二分要 ~16 次探测，插值 3~5 次）。
        lo, hi = None, latest
        times_first = sorted(i.publish_time for i in first if i.publish_time)
        ids_first = sorted(self._live_id(i) for i in first if self._live_id(i))
        t_hi = times_first[-1] if times_first else 0.0
        rate = 1.0
        if len(times_first) > 1 and times_first[-1] > times_first[0] and ids_first:
            rate = max(1.0, (ids_first[-1] - ids_first[0]) / (times_first[-1] - times_first[0]))
        t_lo = None
        budget = max(1, max_pages)
        while budget > 0:
            if lo is None:
                guess = int(hi - rate * max(0.0, t_hi - start_time))
            else:
                if hi - lo <= 50:
                    break
                if t_lo is not None and t_hi > t_lo:
                    guess = int(lo + (start_time - t_lo) / (t_hi - t_lo) * (hi - lo))
                else:
                    guess = (lo + hi) // 2
            guess = max(1, min(guess, hi - 1))
            if lo is not None:
                guess = max(lo + 1, guess)
            page = await probe(guess)
            budget -= 1
            times = [i.publish_time for i in page if i.publish_time]
            if not times:
                lo, t_lo = guess, start_time - 1
                continue
            newest = max(times)
            if newest > start_time:
                hi, t_hi = guess, newest
            else:
                lo, t_lo = guess, newest

        if lo is None:
            # 插值没找到下界：退回二分
            lo, hi = 0, latest
            while hi - lo > 50 and budget > 0:
                mid = (lo + hi) // 2
                page = await probe(mid)
                budget -= 1
                times = [i.publish_time for i in page if i.publish_time]
                if times and max(times) > start_time:
                    hi = mid
                else:
                    lo = mid
        boundary = lo

        K = max(1, min(self.PARALLEL_SEGMENTS, max_pages))
        cuts = [latest + 1]
        for j in range(1, K):
            cuts.append(boundary + (latest + 1 - boundary) * (K - j) // K)
        cuts.append(boundary)

        async def walk(top: int, bottom: int) -> dict:
            out = {}
            cursor = top
            while cursor > bottom:
                page = await probe(cursor)
                if not page:
                    break
                nums = [self._live_id(it) for it in page if self._live_id(it)]
                for it in page:
                    out[it.id] = it
                if not nums:
                    break
                nxt = min(nums)
                if nxt >= cursor:  # 游标没有前进，避免死循环
                    break
                cursor = nxt
            return out

        buckets = await asyncio.gather(*(walk(cuts[j], cuts[j + 1]) for j in range(K)))
        merged = {i.id: i for i in first}
        for bucket in buckets:
            merged.update(bucket)
        items = [
            it for it in merged.values()
            if it.publish_time and start_time <= it.publish_time <= end_time
        ]
        items.sort(key=lambda x: x.publish_time, reverse=True)
        logger.info(f"[格隆汇] 并行回补：{K} 段，窗口内 {len(items)} 条")
        return items

    async def _fetch_channel(self, channel: str, page: int = 1, limit: int = 50,
                             live_id: Optional[str] = None) -> List[NewsItem]:
        """抓取单个频道的直播快讯（支持分页）"""
        url = self.LIVE_API.format(channel=channel)
        params = {"limit": limit}
        if live_id:
            params["liveId"] = live_id
        # all 频道默认只返回重要消息，历史回补需要全部
        if channel == "all":
            params["onlyShowImportant"] = "false"
        data = await self.http.get_json(
            url,
            params=params,
            headers=self.DEFAULT_HEADERS,
        )

        if data.get("statusCode") and data["statusCode"] != 200:
            logger.warning(f"[格隆汇] 频道{channel}返回异常: {data.get('message')}")
            return []

        result = data.get("result", [])
        if not isinstance(result, list):
            return []

        channel_name = self.CHANNEL_MAP.get(channel, channel)
        items = []
        for entry in result:
            item = self._entry_to_item(entry, channel_name)
            if item:
                items.append(item)
        return items

    def _entry_to_item(self, entry: dict, channel_name: str = "热门") -> Optional[NewsItem]:
        """格隆汇直播条目转 NewsItem"""
        try:
            entry_id = str(entry.get("id", ""))
            if not entry_id:
                return None

            title = entry.get("title", "").strip()
            content = entry.get("content", "").strip()

            # 去掉 HTML 标签
            if content:
                content = re.sub(r"<[^>]+>", "", content).strip()

            if not title and not content:
                return None

            # 重要级别 level
            decision = score_gelonghui(entry.get("level", 0))
            importance = decision.level

            if importance < self.min_importance:
                return None

            # 发布时间 createTime (秒级时间戳)
            ctime = entry.get("createTime", 0)
            if isinstance(ctime, (int, float)) and ctime > 1e9:
                publish_time = float(ctime)
            elif isinstance(ctime, str):
                publish_time = parse_time(ctime)
            else:
                publish_time = 0.0

            # 链接
            link = entry.get("link", "") or entry.get("url", "")
            if not link:
                link = f"https://www.gelonghui.com/live/{entry_id}"

            # 关联股票 stockList
            stocks = []
            stock_list = entry.get("stockList") or []
            if isinstance(stock_list, list):
                for s in stock_list:
                    if isinstance(s, dict):
                        code = s.get("stockCode") or s.get("code") or s.get("symbol") or ""
                        if code:
                            stocks.append(code)
                    elif isinstance(s, str):
                        stocks.append(s)

            # 标签 / 主题 subjects
            tags = []
            subjects = entry.get("subjects") or []
            if isinstance(subjects, list):
                for s in subjects:
                    if isinstance(s, dict):
                        name = s.get("name") or s.get("subjectName") or s.get("title") or ""
                        if name:
                            tags.append(name)
                    elif isinstance(s, str):
                        tags.append(s)

            is_breaking = importance >= Importance.IMPORTANT

            item = NewsItem(
                id=f"gelonghui_{entry_id}",
                source=self.source_id,
                source_name=self.source_name,
                title=title or content[:60],
                content=content,
                url=link,
                publish_time=publish_time,
                category="快讯",
                channel=channel_name,
                importance=importance,
                importance_reason=decision.reason,
                related_stocks=stocks,
                tags=tags,
                is_breaking=is_breaking,
                is_update=False,
                raw_data=entry,
            )
            return item
        except Exception as e:
            logger.debug(f"[格隆汇] 解析条目失败: {e}")
            return None
