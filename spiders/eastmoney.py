"""
东方财富网爬虫 (https://www.eastmoney.com)
- 7x24快讯: newsapi.eastmoney.com/kuaixun/v1/getlist_xxx.html
- 财经焦点 / 资讯
- 个股新闻

东方财富接口丰富稳定，反爬弱，是A股最重要的信息源之一。
"""
import re
from typing import List, Optional

from loguru import logger

from models import NewsItem, Importance
from utils.importance import score_eastmoney
from utils.time_parser import parse_time
from .base import BaseSpider


class EastMoneySpider(BaseSpider):
    """东方财富网爬虫"""

    source_id = "eastmoney"
    source_name = "东方财富"
    default_interval = 5.0
    page_parallel = 8

    # 快讯栏目 ID 映射
    COLUMN_MAP = {
        "news_flash": "102",   # 7x24快讯（主栏目）
        "finance": "100",      # 财经焦点
        "stock": "101",        # 股市焦点
        "company": "104",      # 公司
        "industry": "103",     # 产经
        "hk": "105",           # 港股
        "us": "106",           # 美股
    }

    DEFAULT_HEADERS = {
        "Referer": "https://kuaixun.eastmoney.com/",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.columns = self.config.get("columns", ["news_flash"])
        self.min_importance = self.config.get("min_importance", 0)
        self.interval = self.config.get("interval", self.default_interval)

    def _build_url(self, column_id: str, page_size: int = 50, page: int = 1) -> str:
        """构造 kuaixun v1 接口 URL"""
        return (
            f"https://newsapi.eastmoney.com/kuaixun/v1/"
            f"getlist_{column_id}_ajaxResult_{page_size}_{page}_.html"
        )

    async def fetch(self) -> List[NewsItem]:
        items = []
        seen_ids = set()

        for col in self.columns:
            col_id = self.COLUMN_MAP.get(col, "102")
            try:
                col_items = await self._fetch_column(col_id, col)
                for item in col_items:
                    if item.id not in seen_ids:
                        seen_ids.add(item.id)
                        items.append(item)
            except Exception as e:
                logger.debug(f"[东方财富] 栏目 {col} 抓取失败: {e}")

        items.sort(key=lambda x: x.publish_time, reverse=True)
        return items

    async def _fetch_page(self, page: int) -> List[NewsItem]:
        """分页抓取——东方财富通过 page 参数翻页"""
        items = []
        seen_ids = set()

        for col in self.columns:
            col_id = self.COLUMN_MAP.get(col, "102")
            try:
                col_items = await self._fetch_column(col_id, col, page=page)
                for item in col_items:
                    if item.id not in seen_ids:
                        seen_ids.add(item.id)
                        items.append(item)
            except Exception as e:
                logger.debug(f"[东方财富] 栏目 {col} 第{page}页抓取失败: {e}")

        items.sort(key=lambda x: x.publish_time, reverse=True)
        return items

    async def _fetch_column(self, column_id: str, column_name: str, page: int = 1, page_size: int = 50) -> List[NewsItem]:
        """抓取单个栏目（支持分页）"""
        url = self._build_url(column_id, page_size=page_size, page=page)
        text = await self.http.get_text(url, headers=self.DEFAULT_HEADERS)

        # 解析 var ajaxResult={...}; （结尾可能没有分号）
        m = re.search(r'var\s+ajaxResult\s*=\s*(\{[\s\S]*?\})\s*;?\s*$', text)
        if not m:
            # 兜底：从第一个 { 到最后一个 }
            start = text.find("{")
            end = text.rfind("}")
            if start >= 0 and end > start:
                json_str = text[start:end + 1]
            else:
                logger.warning("[东方财富] 无法解析返回格式")
                return []
        else:
            json_str = m.group(1)

        import json
        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as e:
            logger.warning(f"[东方财富] JSON解析失败: {e}")
            return []

        news_list = data.get("LivesList", [])
        items = []
        for entry in news_list:
            item = self._entry_to_item(entry, column_name)
            if item:
                items.append(item)
        return items

    def _entry_to_item(self, entry: dict, channel: str = "news_flash") -> Optional[NewsItem]:
        """东方财富快讯条目转 NewsItem"""
        try:
            entry_id = str(
                entry.get("newsid")
                or entry.get("id")
                or entry.get("art_code")
                or ""
            )
            if not entry_id:
                return None

            title = (
                entry.get("title")
                or entry.get("news_title")
                or ""
            )
            content = (
                entry.get("digest")
                or entry.get("content")
                or entry.get("brief")
                or ""
            )
            # 去掉 HTML 标签
            if content:
                content = re.sub(r"<[^>]+>", "", content).strip()
            if not title and not content:
                return None

            # 重要性：东方财富快讯本身没有明确重要性分级，
            # 先按 newstype 映射，再用标题关键词做有限加权。
            decision = score_eastmoney(entry.get("newstype", 1) or 1, title)
            importance = decision.level

            if importance < self.min_importance:
                return None

            # 发布时间
            pub_time = (
                entry.get("showtime")
                or entry.get("ordertime")
                or entry.get("reporter_time")
                or ""
            )
            publish_time = parse_time(pub_time) if pub_time else 0.0

            # 链接
            url = entry.get("url_w") or entry.get("url_unique") or entry.get("url_m") or ""

            # 标签
            tags = []
            if entry.get("keywords"):
                tags = [t.strip() for t in entry["keywords"].split(",") if t.strip()]
            elif entry.get("column"):
                tags = [entry["column"]]

            # 关联股票：东方财富快讯通常不带直接的股票代码，但可以从 digest 中提取
            stocks = []
            # 尝试提取 6位股票代码
            if content:
                found = re.findall(r"\b(\d{6})\b", content)
                stocks = list(set(found))[:5]  # 去重，最多5个

            # 频道中文名
            channel_cn = {
                "news_flash": "7x24快讯",
                "finance": "财经焦点",
                "stock": "股市焦点",
                "company": "公司新闻",
                "industry": "产经",
                "hk": "港股",
                "us": "美股",
            }.get(channel, channel)

            item = NewsItem(
                id=f"eastmoney_{entry_id}",
                source=self.source_id,
                source_name=self.source_name,
                title=title,
                content=content,
                url=url,
                publish_time=publish_time,
                category="快讯" if channel == "news_flash" else "新闻",
                channel=channel_cn,
                importance=importance,
                importance_reason=decision.reason,
                related_stocks=stocks,
                tags=tags,
                is_breaking=importance >= Importance.IMPORTANT,
                raw_data=entry,
            )
            return item
        except Exception as e:
            logger.debug(f"[东方财富] 解析条目失败: {e}")
            return None
