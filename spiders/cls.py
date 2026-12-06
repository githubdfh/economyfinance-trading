"""
财联社爬虫 (https://www.cls.cn)
- 电报/快讯 (roll/telegraph) - A股最及时的快讯源之一
- 深度文章 (depth)

接口签名算法: sign = MD5(SHA1(sorted_query_string))
"""
import hashlib
import re
from typing import List, Optional
from urllib.parse import urlencode

from loguru import logger

from models import NewsItem, Importance
from utils.importance import score_cls
from utils.time_parser import parse_time
from .base import BaseSpider


def _calc_sign(params: dict) -> str:
    """
    财联社签名算法：
    1. 参数按 key 字母顺序排序
    2. 拼接成 key=value&key=value 格式
    3. SHA1 哈希
    4. MD5 哈希结果
    """
    sorted_items = sorted(params.items(), key=lambda x: x[0])
    query = urlencode(sorted_items)
    sha1 = hashlib.sha1(query.encode("utf-8")).hexdigest()
    md5 = hashlib.md5(sha1.encode("utf-8")).hexdigest()
    return md5


class CLSSpider(BaseSpider):
    """财联社爬虫"""

    source_id = "cls"
    source_name = "财联社"
    default_interval = 5.0

    # 电报列表接口
    ROLL_LIST_URL = "https://www.cls.cn/v1/roll/get_roll_list"

    # 基础参数
    BASE_PARAMS = {
        "app": "CailianpressWeb",
        "os": "web",
        "sv": "8.7.9",
    }

    # 注意：财联社对 UA 敏感，fake-useragent 可能被识别
    # 必须使用标准浏览器 UA + JSON 请求头
    DEFAULT_HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Referer": "https://www.cls.cn/telegraph",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.channels = self.config.get("channels", ["telegraph"])
        self.min_importance = self.config.get("min_importance", 0)
        self.interval = self.config.get("interval", self.default_interval)
        # 历史回补游标：财联社用 last_time（秒）向过去翻页，
        # 不是 page。之前把秒乘了 1000 当毫秒传，接口直接忽略，
        # 于是每一页都返回同样的最新 50 条。
        self._history_cursor: float = 0.0

    async def fetch(self) -> List[NewsItem]:
        """抓取最新电报"""
        items = []
        if "telegraph" in self.channels:
            items.extend(await self._fetch_roll())
        items.sort(key=lambda x: x.publish_time, reverse=True)
        return items

    async def _fetch_roll(self, last_time: float = 0.0, page: Optional[int] = None) -> List[NewsItem]:
        """
        抓取电报列表（带签名）。

        参数:
            last_time: 上一页最后一条的时间戳（秒），用于加载更早的历史
            page: 页码（可选，不传则使用默认参数）
        """
        items = []
        try:
            params = {
                **self.BASE_PARAMS,
                "rn": 50,
                "refresh_type": 1,  # 1=加载历史, 2=刷新最新
            }
            # page 参数（财联社接口可能不支持 page 翻页，仅作尝试）
            if page is not None and page > 1:
                params["page"] = page
            # last_time 是秒级游标（不是毫秒）：接口返回该时刻之前的一页。
            # 传毫秒会被当成未来时间，接口原样返回最新页。
            if last_time and last_time > 0:
                # 减 1 秒：接口对 last_time 是"含"的，不减会重复返回游标那一条
                params["last_time"] = max(1, int(last_time) - 1)
                params["refresh_type"] = 1  # 加载历史方向
            # 添加签名
            params["sign"] = _calc_sign(params)

            data = await self.http.get_json(
                self.ROLL_LIST_URL,
                params=params,
                headers=self.DEFAULT_HEADERS,
            )
            items = self._parse_roll_list(data)
        except Exception as e:
            if page is None or page == 1:
                logger.debug(f"[财联社] 接口抓取失败: {e}，尝试备用方式")
                # 备用：抓页面解析 __NEXT_DATA__
                try:
                    items = await self._fetch_page_ssr()
                except Exception as e2:
                    logger.warning(f"[财联社] 备用方式也失败: {e2}")

        return items

    async def _fetch_page(self, page: int) -> List[NewsItem]:
        """分页抓取——用 last_time 秒级游标向过去翻页"""
        if "telegraph" not in self.channels:
            return []

        if page == 1:
            items = await self._fetch_roll()
            self._history_cursor = min(
                (i.publish_time for i in items if i.publish_time), default=0.0
            )
            return items

        if not self._history_cursor:
            return []

        previous_cursor = self._history_cursor
        items = await self._fetch_roll(last_time=self._history_cursor)
        if items:
            self._history_cursor = min(
                (i.publish_time for i in items if i.publish_time),
                default=previous_cursor,
            )
            # 接口没有前进（仍返回同一页）时停止，避免白翻 max_pages 次
            if self._history_cursor >= previous_cursor:
                return []
        return items

    def _parse_roll_list(self, data: dict) -> List[NewsItem]:
        """解析电报列表返回"""
        items = []
        # 数据结构: data.data.roll_data 或 data.roll_data
        roll_data = (
            data.get("data", {}).get("roll_data")
            or data.get("data", {}).get("list")
            or data.get("data")
            or data.get("roll_data")
            or []
        )

        if isinstance(roll_data, dict):
            roll_data = roll_data.get("roll_data") or roll_data.get("list") or []

        if not isinstance(roll_data, list):
            return items

        for entry in roll_data:
            item = self._entry_to_item(entry)
            if item:
                items.append(item)
        return items

    async def _fetch_page_ssr(self) -> List[NewsItem]:
        """备用：从电报页面提取 __NEXT_DATA__ 数据"""
        items = []
        try:
            html = await self.http.get_text(
                "https://www.cls.cn/telegraph",
                headers=self.DEFAULT_HEADERS,
            )
            # 查找 __NEXT_DATA__
            m = re.search(
                r'<script[^>]*id="__NEXT_DATA__"[^>]*>(\{[\s\S]*?\})</script>',
                html,
            )
            if not m:
                # 尝试其他 SSR 格式
                m = re.search(r'window\.__INITIAL_STATE__\s*=\s*(\{[\s\S]*?\})\s*;', html)
            if not m:
                logger.debug("[财联社] 页面未找到SSR数据")
                return items

            import json
            try:
                ssr_data = json.loads(m.group(1))
            except Exception:
                return items

            # 递归查找 roll_data
            items = self._extract_roll_from_ssr(ssr_data)
        except Exception as e:
            logger.debug(f"[财联社] SSR抓取失败: {e}")
        return items

    def _extract_roll_from_ssr(self, data: dict) -> List[NewsItem]:
        """从 SSR 数据中递归提取电报列表"""
        items = []
        found_lists = []

        def _walk(obj):
            if isinstance(obj, dict):
                for key in ("roll_data", "list", "telegraphList", "rollList"):
                    if key in obj and isinstance(obj[key], list):
                        found_lists.append(obj[key])
                for v in obj.values():
                    _walk(v)
            elif isinstance(obj, list):
                for v in obj:
                    _walk(v)

        _walk(data)

        for lst in found_lists:
            for entry in lst:
                if isinstance(entry, dict) and ("id" in entry or "article_id" in entry):
                    item = self._entry_to_item(entry)
                    if item:
                        items.append(item)

        # 去重
        seen = set()
        unique = []
        for item in items:
            if item.id not in seen:
                seen.add(item.id)
                unique.append(item)
        return unique

    def _entry_to_item(self, entry: dict) -> Optional[NewsItem]:
        """财联社电报条目转 NewsItem"""
        try:
            entry_id = str(
                entry.get("id")
                or entry.get("article_id")
                or entry.get("item_id")
                or ""
            )
            if not entry_id:
                return None

            title = (
                entry.get("title")
                or entry.get("article_title")
                or entry.get("brief")
                or ""
            )
            content = (
                entry.get("content")
                or entry.get("brief")
                or entry.get("digest")
                or entry.get("description")
                or ""
            )
            # 如果标题和内容一样，内容优先，标题从内容提取
            if not title and content:
                title = content[:60]
            if not title and not content:
                return None

            # 重要级别：level（数字/字母 A/B/C）+ is_top/is_red
            raw_level = entry.get("level")
            if raw_level is None:
                raw_level = entry.get("importance") or entry.get("type") or 0
            decision = score_cls(
                raw_level,
                is_top=bool(entry.get("is_top")),
                is_red=bool(entry.get("is_red")),
            )
            importance = decision.level

            if importance < self.min_importance:
                return None

            # 发布时间
            ctime = (
                entry.get("ctime")
                or entry.get("publish_time")
                or entry.get("created_at")
                or 0
            )
            if isinstance(ctime, (int, float)) and ctime > 1e9:
                publish_time = float(ctime)
            elif isinstance(ctime, str):
                publish_time = parse_time(ctime)
            else:
                publish_time = 0.0

            # 标签 / 主题
            tags = []
            subjects = entry.get("subjects") or []
            if isinstance(subjects, list):
                for s in subjects:
                    if isinstance(s, dict):
                        name = s.get("subject_name") or s.get("name") or ""
                        if name:
                            tags.append(name)
                    elif isinstance(s, str):
                        tags.append(s)

            entry_tags = entry.get("tags", [])
            if isinstance(entry_tags, list):
                for t in entry_tags:
                    if isinstance(t, dict):
                        name = t.get("name") or ""
                        if name:
                            tags.append(name)
                    elif isinstance(t, str):
                        tags.append(t)

            # 关联股票
            stocks = []
            stock_list = entry.get("stock_list") or entry.get("stocks") or entry.get("related_stocks") or []
            if isinstance(stock_list, list):
                for s in stock_list:
                    if isinstance(s, dict):
                        code = s.get("code") or s.get("stock_code") or s.get("secu_code") or ""
                        if code:
                            stocks.append(code)
                    elif isinstance(s, str):
                        stocks.append(s)

            # 是否为广告
            if entry.get("is_ad") or entry.get("ad_id"):
                return None  # 跳过广告

            item = NewsItem(
                id=f"cls_{entry_id}",
                source=self.source_id,
                source_name=self.source_name,
                title=title,
                content=content,
                url=entry.get("shareurl") or f"https://www.cls.cn/detail/{entry_id}",
                publish_time=publish_time,
                category="快讯",
                channel=entry.get("category_name") or "telegraph",
                importance=importance,
                importance_reason=decision.reason,
                related_stocks=stocks,
                tags=tags,
                is_breaking=importance >= Importance.IMPORTANT,
                is_update=bool(entry.get("modified_time") and entry.get("modified_time") != ctime),
                raw_data=entry,
            )
            return item
        except Exception as e:
            logger.debug(f"[财联社] 解析条目失败: {e}")
            return None
