"""
同花顺财经爬虫 (https://news.10jqka.com.cn)
- 7x24快讯
- 财经新闻

同花顺接口稳定，快讯质量较高。
"""
import re
from typing import List, Optional

from loguru import logger

from models import NewsItem, Importance
from utils.importance import score_ths
from utils.time_parser import parse_time
from .base import BaseSpider


class THSSpider(BaseSpider):
    """同花顺财经爬虫"""

    source_id = "ths"
    source_name = "同花顺"
    default_interval = 8.0
    page_parallel = 12

    # 7x24快讯接口
    FLASH_URL = "https://news.10jqka.com.cn/tapp/news/push/stock"
    # 备用：快讯页面
    FLASH_PAGE = "https://news.10jqka.com.cn/realtimenews.html"

    DEFAULT_HEADERS = {
        "Referer": "https://news.10jqka.com.cn/",
        "Origin": "https://news.10jqka.com.cn",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.columns = self.config.get("columns", ["flash"])
        self.min_importance = self.config.get("min_importance", 0)
        self.interval = self.config.get("interval", self.default_interval)

    async def fetch(self) -> List[NewsItem]:
        items = []
        if "flash" in self.columns:
            items.extend(await self._fetch_flash())

        items.sort(key=lambda x: x.publish_time, reverse=True)
        return items

    async def _fetch_page(self, page: int) -> List[NewsItem]:
        """分页抓取——同花顺通过 page 参数翻页"""
        items = []
        if "flash" in self.columns:
            items.extend(await self._fetch_flash(page=page))

        items.sort(key=lambda x: x.publish_time, reverse=True)
        return items

    async def _fetch_flash(self, page: int = 1, size: int = 50) -> List[NewsItem]:
        """抓取7x24快讯（支持分页）"""
        items = []
        # 方式一：API 接口
        try:
            data = await self.http.get_json(
                self.FLASH_URL,
                params={
                    "page": page,
                    "size": size,
                    "type": "stock",
                },
                headers=self.DEFAULT_HEADERS,
            )
            items = self._parse_flash(data)
        except Exception as e:
            logger.debug(f"[同花顺] API接口失败: {e}")

        # 方式二：HTML 页面兜底
        if not items:
            try:
                items = await self._fetch_flash_html()
            except Exception as e:
                logger.warning(f"[同花顺] 全部抓取失败: {e}")

        return items

    def _parse_flash(self, data: dict) -> List[NewsItem]:
        """解析快讯 API 返回"""
        items = []
        news_list = (
            data.get("data", {}).get("list")
            or data.get("data")
            or data.get("list")
            or data.get("news")
            or []
        )

        if isinstance(news_list, dict):
            news_list = news_list.get("list") or news_list.get("data") or []

        if not isinstance(news_list, list):
            return items

        for entry in news_list:
            item = self._entry_to_item(entry)
            if item:
                items.append(item)
        return items

    async def _fetch_flash_html(self) -> List[NewsItem]:
        """HTML 页面抓取兜底"""
        items = []
        try:
            html = await self.http.get_text(self.FLASH_PAGE, headers=self.DEFAULT_HEADERS)
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")

            # 同花顺快讯常见结构
            for item_el in soup.select(".list-item, .news-item, .item, li"):
                title_el = item_el.select_one(".title, a, h3, h4, .arc-title")
                time_el = item_el.select_one(".time, .date, .pub-time")
                content_el = item_el.select_one(".content, .desc, .digest, .intro")

                if not title_el:
                    continue

                title = title_el.get_text(strip=True)
                if len(title) < 5:
                    continue

                link = title_el.get("href", "")
                if link and link.startswith("//"):
                    link = "https:" + link
                elif link and link.startswith("/"):
                    link = "https://news.10jqka.com.cn" + link

                content = content_el.get_text(strip=True) if content_el else ""
                time_text = time_el.get_text(strip=True) if time_el else ""
                publish_time = parse_time(time_text) if time_text else 0.0

                # 提取 ID
                art_id = ""
                m = re.search(r"/(\d+)\.shtml", link) or re.search(r"/c/([a-z0-9]+)", link)
                if m:
                    art_id = m.group(1)

                items.append(NewsItem(
                    id=f"ths_{art_id}" if art_id else f"ths_html_{hash(title)}",
                    source=self.source_id,
                    source_name=self.source_name,
                    title=title,
                    content=content,
                    url=link,
                    publish_time=publish_time,
                    category="快讯",
                    channel="7x24",
                    importance=Importance.NORMAL,
                    importance_reason="同花顺 HTML兜底：无原生等级 → 2星（一般）",
                ))
        except Exception as e:
            logger.debug(f"[同花顺] HTML抓取失败: {e}")
        return items

    def _entry_to_item(self, entry: dict) -> Optional[NewsItem]:
        """同花顺条目转 NewsItem"""
        try:
            entry_id = str(
                entry.get("id")
                or entry.get("newsId")
                or entry.get("articleId")
                or entry.get("seq")
                or ""
            )
            if not entry_id:
                return None

            title = (
                entry.get("title")
                or entry.get("newsTitle")
                or entry.get("headline")
                or ""
            )
            content = (
                entry.get("content")
                or entry.get("digest")
                or entry.get("description")
                or entry.get("brief")
                or ""
            )
            if not title and not content:
                return None

            # 重要性：同花顺可能用 importance/level/priority/isImportant，
            # 取第一个有值的字段，保留字段名用于审计。
            importance_field = "importance"
            importance_raw = 0
            for key in ("importance", "level", "priority", "isImportant"):
                value = entry.get(key)
                if value not in (None, 0, ""):
                    importance_field = key
                    importance_raw = value
                    break
            decision = score_ths(importance_raw, field=importance_field)
            importance = decision.level

            if importance < self.min_importance:
                return None

            # 发布时间
            pub_time = (
                entry.get("publishTime")
                or entry.get("publish_time")
                or entry.get("ctime")
                or entry.get("addTime")
                or entry.get("time")
                or 0
            )
            if isinstance(pub_time, (int, float)) and pub_time > 1e9:
                publish_time = float(pub_time) / 1000 if pub_time > 1e12 else float(pub_time)
            elif isinstance(pub_time, str):
                publish_time = parse_time(pub_time)
            else:
                publish_time = 0.0

            # 链接
            url = entry.get("url") or entry.get("link") or entry.get("weburl") or ""
            if not url and entry_id:
                url = f"https://news.10jqka.com.cn/{entry_id}.shtml"

            # 标签（同花顺 tags 是 dict 列表：[{id, name}]）
            tags = []
            raw_tags = entry.get("tags") or entry.get("tagInfo") or []
            if isinstance(raw_tags, list):
                for t in raw_tags:
                    if isinstance(t, dict):
                        name = t.get("name") or t.get("tag_name") or ""
                        if name:
                            tags.append(name)
                    elif isinstance(t, str):
                        tags.append(t)
            # tag 字段是字符串，如 "A股"
            tag_str = entry.get("tag", "")
            if tag_str and isinstance(tag_str, str) and tag_str not in tags:
                tags.append(tag_str)

            # 关联股票
            stocks = []
            # stock 字段（同花顺 stock 通常是 list）
            stock_list = entry.get("stock") or entry.get("stocks") or entry.get("relatedStocks") or []
            if isinstance(stock_list, list):
                for s in stock_list:
                    if isinstance(s, dict):
                        code = s.get("code") or s.get("stockCode") or s.get("stock_code") or ""
                        if code:
                            stocks.append(code)
                    elif isinstance(s, str):
                        stocks.append(s)
            # field 字段：[{"name":"数字经济","stockCode":"885976","stockMarket":"48"}]
            field_list = entry.get("field") or []
            if isinstance(field_list, list):
                for f in field_list:
                    if isinstance(f, dict):
                        code = f.get("stockCode") or f.get("code") or ""
                        if code and code not in stocks:
                            stocks.append(code)

            # 频道
            channel = entry.get("channel") or entry.get("category") or "flash"

            item = NewsItem(
                id=f"ths_{entry_id}",
                source=self.source_id,
                source_name=self.source_name,
                title=title,
                content=content,
                url=url,
                publish_time=publish_time,
                category="快讯",
                channel=channel if isinstance(channel, str) else "flash",
                importance=importance,
                importance_reason=decision.reason,
                related_stocks=stocks,
                tags=tags,
                is_breaking=importance >= Importance.IMPORTANT,
                is_update=bool(entry.get("isUpdate") or entry.get("modifyTime")),
                raw_data=entry,
            )
            return item
        except Exception as e:
            logger.debug(f"[同花顺] 解析条目失败: {e}")
            return None
