"""
证券时报爬虫 (https://www.stcn.com)
- 快讯: /article/list.html?type=kx  (返回JSON)
- 实时增量: /public/kx-notify.html (每5秒轮询)
- 其他栏目: /article/list.html?type=yw/finance/... (返回HTML片段)

需要携带请求头: X-Requested-With: XMLHttpRequest
"""
import re
from typing import List, Optional

from loguru import logger

from models import NewsItem, Importance
from utils.importance import score_stcn, to_int
from utils.time_parser import parse_time
from .base import BaseSpider


class STCNSpider(BaseSpider):
    """证券时报爬虫"""

    source_id = "stcn"
    source_name = "证券时报"
    default_interval = 10.0
    page_parallel = 12

    # 快讯列表（JSON格式）
    KUAIXUN_URL = "https://www.stcn.com/article/list.html"

    DEFAULT_HEADERS = {
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://www.stcn.com/article/list.html?type=kx",
        "Accept": "application/json, text/javascript, */*; q=0.01",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.columns = self.config.get("columns", ["kuaixun"])
        self.min_importance = self.config.get("min_importance", 0)
        self.interval = self.config.get("interval", self.default_interval)

    async def fetch(self) -> List[NewsItem]:
        items = []
        if "kuaixun" in self.columns:
            items.extend(await self._fetch_kuaixun())

        items.sort(key=lambda x: x.publish_time, reverse=True)
        return items

    async def _fetch_page(self, page: int) -> List[NewsItem]:
        """分页抓取——证券时报通过 page_time/page 参数尝试翻页"""
        items = []
        if "kuaixun" in self.columns:
            items.extend(await self._fetch_kuaixun(page=page))

        items.sort(key=lambda x: x.publish_time, reverse=True)
        return items

    async def _fetch_kuaixun(self, page: int = 1) -> List[NewsItem]:
        """抓取快讯（JSON接口，支持分页）

        page_time 参数可能是页码或时间游标，这里先用 page 作为 page_time 尝试翻页。
        """
        items = []
        try:
            data = await self.http.get_json(
                self.KUAIXUN_URL,
                params={
                    "type": "kx",
                    "page_time": page,
                    "page": page,
                },
                headers=self.DEFAULT_HEADERS,
            )
            items = self._parse_kuaixun(data)
        except Exception as e:
            if page == 1:
                logger.debug(f"[证券时报] 快讯接口失败: {e}")
                # 兜底：HTML 页面（仅第一页）
                try:
                    items = await self._fetch_html_fallback()
                except Exception as e2:
                    logger.warning(f"[证券时报] 兜底也失败: {e2}")

        return items

    def _parse_kuaixun(self, data: dict) -> List[NewsItem]:
        """解析快讯 JSON 返回"""
        items = []
        # state: 1=成功
        state = data.get("state", 0)
        if state != 1:
            logger.debug(f"[证券时报] 返回状态异常: {state}, msg={data.get('msg')}")
            return items

        news_list = data.get("data", [])
        if not isinstance(news_list, list):
            return items

        for entry in news_list:
            item = self._entry_to_item(entry)
            if item:
                items.append(item)
        return items

    async def _fetch_html_fallback(self) -> List[NewsItem]:
        """HTML 页面兜底"""
        items = []
        try:
            html = await self.http.get_text(
                "https://www.stcn.com/",
                headers={
                    "User-Agent": self.http.ua.random,
                    "Referer": "https://www.stcn.com/",
                },
            )
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")

            for item_el in soup.select(".news-li, .main-list li, .news_list li, li"):
                a = item_el.select_one("a[href*='/article/detail/']")
                if not a:
                    continue

                title = a.get_text(strip=True)
                if not title or len(title) < 5:
                    continue

                link = a.get("href", "")
                if link and link.startswith("/"):
                    link = "https://www.stcn.com" + link

                time_el = item_el.select_one(".time, .date")
                time_text = time_el.get_text(strip=True) if time_el else ""
                publish_time = parse_time(time_text) if time_text else 0.0

                art_id = ""
                m = re.search(r"/detail/(\d+)", link)
                if m:
                    art_id = m.group(1)

                items.append(NewsItem(
                    id=f"stcn_{art_id}" if art_id else f"stcn_html_{hash(title)}",
                    source=self.source_id,
                    source_name=self.source_name,
                    title=title,
                    content="",
                    url=link,
                    publish_time=publish_time,
                    category="快讯",
                    channel="kuaixun",
                    importance=Importance.NORMAL,
                    importance_reason="证券时报 HTML兜底：无原生等级 → 2星（一般）",
                ))
        except Exception as e:
            logger.debug(f"[证券时报] HTML兜底失败: {e}")
        return items

    def _entry_to_item(self, entry: dict) -> Optional[NewsItem]:
        """证券时报快讯条目转 NewsItem"""
        try:
            entry_id = str(entry.get("id") or entry.get("article_id") or "")
            if not entry_id:
                return None

            title = entry.get("title", "").strip()
            content = entry.get("content", "").strip()

            # 去掉 HTML 标签
            if content:
                content = re.sub(r"<[^>]+>", "", content).strip()

            if not title and not content:
                return None

            # 重要性：isRed=1=红标题（重要），isTop=置顶
            raw_is_red = entry.get("isRed") or 0
            raw_is_top = entry.get("isTop") or 0
            decision = score_stcn(raw_is_red, raw_is_top, title)
            importance = decision.level

            if importance < self.min_importance:
                return None

            # 发布时间：time (毫秒) / show_time (秒)
            pub_time_ms = entry.get("time") or 0
            pub_time_s = entry.get("show_time") or 0

            if pub_time_ms and int(pub_time_ms) > 1e12:
                publish_time = float(pub_time_ms) / 1000
            elif pub_time_s:
                publish_time = float(pub_time_s)
            else:
                publish_time = 0.0

            # 链接
            url = entry.get("url") or entry.get("share_url") or ""
            if url and url.startswith("/"):
                url = "https://www.stcn.com" + url
            if not url and entry_id:
                url = f"https://www.stcn.com/article/detail/{entry_id}.html"

            # 标签和关联股票
            tags = []
            stocks = []

            tags_data = entry.get("tags", [])
            if isinstance(tags_data, list):
                # tags 结构: [[{name,title,tag_id,url}], [{name,stock_code,code,url}]]
                for group in tags_data:
                    if isinstance(group, list):
                        for tag in group:
                            if isinstance(tag, dict):
                                name = tag.get("name") or tag.get("title") or ""
                                if name:
                                    tags.append(name)
                                # 关联股票
                                stock_code = tag.get("stock_code") or tag.get("code") or ""
                                if stock_code and stock_code not in stocks:
                                    stocks.append(stock_code)

            item = NewsItem(
                id=f"stcn_{entry_id}",
                source=self.source_id,
                source_name=self.source_name,
                title=title,
                content=content,
                url=url,
                publish_time=publish_time,
                category="快讯",
                channel="kuaixun",
                importance=importance,
                importance_reason=decision.reason,
                related_stocks=stocks,
                tags=tags,
                is_breaking=bool(to_int(raw_is_red, 0)) or bool(to_int(raw_is_top, 0)),
                raw_data=entry,
            )
            return item
        except Exception as e:
            logger.debug(f"[证券时报] 解析条目失败: {e}")
            return None
