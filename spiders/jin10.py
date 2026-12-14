"""
金十数据爬虫 (https://www.jin10.com)
- 实时模式：WebSocket 订阅快讯推送
- 轮询模式：HTTP 请求 flash_newest.js (JSONP格式)
- 历史数据：flash-api 的 max_time 游标（flash_{YYYYMMDD}.js 已失效）
- 财经日历：日例数据接口

注意：接口可能随版本变化，实际使用前请用浏览器开发者工具抓包验证。
"""
import asyncio
import json
import re
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from loguru import logger

from models import NewsItem, Importance
from utils.importance import score_jin10
from utils.time_parser import parse_time
from .base import BaseSpider


CST = timezone(timedelta(hours=8))


class Jin10Spider(BaseSpider):
    """金十数据爬虫"""

    source_id = "jin10"
    SLICES = 16
    source_name = "金十数据"
    default_interval = 5.0

    # 快讯接口（最新页，JSONP 格式）
    FLASH_NEWEST_URL = "https://www.jin10.com/flash_newest.js"

    # 历史快讯接口。
    # 注意：flash_{YYYYMMDD}.js 这个"按天归档文件"已经不存在了——无论
    # 当天还是历史日，www/flash 两个域名都返回 404，所以旧逻辑里
    # "当天 404 就把整段历史回补放弃"其实从一开始就回补不了任何一天。
    # 真正可用的是 flash-api：用 max_time 游标从 end_time 向过去翻页，
    # 每页固定 21 条，可以一直翻到窗口起点。
    FLASH_API_URL = "https://flash-api.jin10.com/get_flash_list"
    FLASH_API_HEADERS = {
        "Referer": "https://www.jin10.com/",
        "x-app-id": "bVBF4FyRTn5NJF5n",
        "x-version": "1.0.0",
    }

    # WebSocket 地址（可能需要根据实际版本调整）
    WS_URLS = [
        "wss://ws.jin10.com/",
        "wss://wss.jin10.com/",
    ]

    # 财经日历
    CALENDAR_URL = "https://rili.jin10.com/daydata"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.mode = self.config.get("mode", "polling")  # websocket | polling
        self.min_importance = self.config.get("min_importance", 0)
        self.fetch_calendar = self.config.get("fetch_calendar", False)
        self._ws = None

    # =============== 轮询模式 ===============

    async def fetch(self) -> List[NewsItem]:
        """HTTP 轮询最新快讯"""
        items = []
        try:
            text = await self.http.get_text(
                self.FLASH_NEWEST_URL,
                headers={
                    "Referer": "https://www.jin10.com/",
                },
            )
            items = self._parse_flash_js(text)
        except Exception as e:
            logger.warning(f"[金十数据] 抓取快讯失败: {e}")

        return items

    async def _fetch_page(self, page: int) -> List[NewsItem]:
        """分页抓取——金十不适用 page 翻页，用 fetch_range 替代"""
        if page == 1:
            return await self.fetch()
        return []

    async def fetch_range(
        self, start_time: float, end_time: float, max_pages: int = 20
    ) -> List[NewsItem]:
        """
        按时间范围批量抓取。

        策略：
        1. 用 flash-api 的 max_time 游标，从窗口终点向过去逐页回补；
           某页失败只记录并保留已抓到的部分，不再整体退化。
        2. 再合并一次 flash_newest.js 最新页，按 URL/ID 去重，
           补上"接口刚出、还没进入历史游标"的增量。
        3. 只有历史侧一条都没拿到时才退化为基类翻页，并明确记录原因。
        """
        collected: dict[str, NewsItem] = {}
        pages = 0
        last_error = ""

        # max_time 是"含"的（会重复返回游标那一条），靠 ID 去重即可
        now_ts = datetime.now(CST).timestamp()
        window_end = min(end_time, now_ts)
        window_start = start_time

        async def walk(s_start: float, s_end: float):
            """从一个时间切片的末端向过去走 max_time 游标，直到 oldest < s_start。"""
            found: dict[str, NewsItem] = {}
            seen_history_ids: set[str] = set()
            n_pages = 0
            error = ""
            cursor_dt = datetime.fromtimestamp(min(s_end, now_ts), CST)
            while n_pages < max_pages:
                cursor = cursor_dt.strftime("%Y-%m-%d %H:%M:%S")
                try:
                    rows = await self._fetch_history_page(cursor)
                except Exception as e:
                    status = getattr(getattr(e, "response", None), "status_code", None)
                    error = f"{type(e).__name__}: {e}"
                    if status == 404:
                        logger.warning(
                            f"[金十数据] 历史接口 404（max_time={cursor}），保留已抓到 {len(found)} 条"
                        )
                    elif status in (403, 429):
                        logger.warning(
                            f"[金十数据] 历史接口被限流/反爬（HTTP {status}，max_time={cursor}），"
                            f"保留已抓到 {len(found)} 条"
                        )
                    elif status is not None and status >= 500:
                        logger.warning(
                            f"[金十数据] 历史接口服务异常（HTTP {status}，max_time={cursor}），"
                            f"保留已抓到 {len(found)} 条"
                        )
                    else:
                        logger.warning(
                            f"[金十数据] 历史接口请求失败（max_time={cursor}）：{error}，"
                            f"保留已抓到 {len(found)} 条"
                        )
                    break

                if not rows:
                    break

                n_pages += 1
                page_ids = {str(r.get("id", "")) for r in rows if r.get("id")}
                new_ids = page_ids - seen_history_ids
                seen_history_ids |= page_ids

                page_times = []
                for entry in rows:
                    entry_time = parse_time(entry.get("time", "") or entry.get("pub_time", ""))
                    if entry_time:
                        page_times.append(entry_time)

                    item = self._entry_to_item(entry)
                    if not item or not item.publish_time:
                        continue
                    if start_time <= item.publish_time <= end_time and item.id not in found:
                        found[item.id] = item

                if not page_times:
                    break

                oldest = min(page_times)
                if not new_ids and n_pages > 1:
                    logger.warning(
                        f"[金十数据] 历史接口分页未前进（max_time={cursor}），停止回补"
                    )
                    break

                if oldest < s_start:
                    break

                next_dt = datetime.fromtimestamp(oldest, CST)
                if next_dt >= cursor_dt:
                    break
                cursor_dt = next_dt
            return found, n_pages, error

        # 把窗口按时间切成 K 段，各段独立走 max_time 游标并并发——游标值是时间，
        # 所以每段可以各自从段末开始，无需前一段的结果。
        K = max(1, min(int(getattr(self, "SLICES", 6)), max(1, max_pages)))
        if window_end > window_start:
            outs = await asyncio.gather(*(
                walk(window_start + (window_end - window_start) * i / K,
                     window_start + (window_end - window_start) * (i + 1) / K)
                for i in range(K)
            ))
            for found, n_pages, error in outs:
                collected.update(found)
                pages += n_pages
                if error:
                    last_error = error

        # 合并最新页：历史游标可能还没收录刚发布的几条
        try:
            latest_items = await self.fetch()
            added = 0
            for item in latest_items:
                if (item.publish_time
                        and start_time <= item.publish_time <= end_time
                        and item.id not in collected):
                    collected[item.id] = item
                    added += 1
            if added:
                logger.debug(f"[金十数据] 最新页补充 {added} 条窗口内增量")
        except Exception as e:
            logger.warning(f"[金十数据] 最新页兜底抓取失败: {e}")

        if not collected:
            reason = last_error or "历史接口返回空"
            logger.warning(
                f"[金十数据] 窗口内未取到任何历史数据（{reason}），"
                f"退化为基类最新页模式"
            )
            return await super().fetch_range(start_time, end_time, max_pages)

        all_items = sorted(collected.values(), key=lambda x: x.publish_time, reverse=True)
        logger.info(
            f"[金十数据] 回补完成：{pages} 页，窗口内 {len(all_items)} 条，"
            f"{self._fmt(all_items[-1].publish_time)} ~ {self._fmt(all_items[0].publish_time)}"
        )
        return all_items

    async def _fetch_history_page(self, max_time: str) -> List[dict]:
        """调用 flash-api 拉取 max_time（含）之前的一页历史快讯。"""
        data = await self.http.get_json(
            self.FLASH_API_URL,
            params={"max_time": max_time, "channel": "-8200", "vip": "1"},
            headers=self.FLASH_API_HEADERS,
        )
        if not isinstance(data, dict):
            return []
        status = data.get("status", 200)
        if status != 200:
            raise RuntimeError(f"flash-api status={status} message={data.get('message')}")
        rows = data.get("data") or []
        return rows if isinstance(rows, list) else []

    @staticmethod
    def _fmt(ts: float) -> str:
        return datetime.fromtimestamp(ts, CST).strftime("%Y-%m-%d %H:%M:%S")

    def _parse_flash_js(self, text: str) -> List[NewsItem]:
        """解析 flash_newest.js 的 JSONP 格式"""
        items = []
        # 尝试多种变量名格式：var newest / var flash_newest / var flash
        m = re.search(r'var\s+(?:newest|flash_newest|flash)\s*=\s*(\[[\s\S]*?\])\s*;', text)
        if not m:
            # 兜底：尝试提取第一个数组
            m = re.search(r"(\[[\s\S]*\])", text)
        if not m:
            logger.warning("[金十数据] 无法解析 flash_newest.js 格式")
            return items

        try:
            data = json.loads(m.group(1))
        except json.JSONDecodeError as e:
            logger.warning(f"[金十数据] JSON解析失败: {e}")
            return items

        for entry in data:
            item = self._entry_to_item(entry)
            if item:
                items.append(item)

        return items

    def _entry_to_item(self, entry: dict) -> Optional[NewsItem]:
        """将金十的快讯条目转为 NewsItem"""
        try:
            entry_id = str(entry.get("id", ""))
            if not entry_id:
                return None

            # 金十的 important 字段: 0=普通, 1=重要, 2=重磅, 3=超级
            raw_imp = entry.get("data", {}).get("important", 0) or entry.get("important", 0)
            decision = score_jin10(raw_imp)
            importance = decision.level

            if importance < self.min_importance:
                return None

            title = entry.get("data", {}).get("title", "")
            content = entry.get("data", {}).get("content", "")
            if not title and not content:
                # 有的结构不同
                title = entry.get("title", "")
                content = entry.get("content", "")

            time_str = entry.get("time", "") or entry.get("pub_time", "")
            publish_time = parse_time(time_str)

            tags = entry.get("tags", []) or []
            if isinstance(tags, str):
                tags = [t.strip() for t in tags.split(",") if t.strip()]

            # 关联股票（金十快讯通常没有直接的股票代码，但可以从 tags/内容中提取）
            related = []
            # 从tags中尝试提取股票代码
            for tag in tags:
                code_m = re.search(r"(\d{6})", tag)
                if code_m:
                    related.append(code_m.group(1))

            # 是否为快讯/突发
            is_breaking = importance >= Importance.MAJOR

            channel = "快讯"
            if entry.get("type") == 1:
                channel = "财经日历"
            elif entry.get("type") == 2:
                channel = "行情异动"

            item = NewsItem(
                id=f"jin10_{entry_id}",
                source=self.source_id,
                source_name=self.source_name,
                title=title or content[:50],
                content=content,
                url=f"https://www.jin10.com/flash/{entry_id}.html",
                publish_time=publish_time,
                category="快讯" if entry.get("type", 0) == 0 else "数据",
                channel=channel,
                importance=importance,
                importance_reason=decision.reason,
                related_stocks=related,
                tags=tags,
                is_breaking=is_breaking,
                is_update=bool(entry.get("modify_time")),
                raw_data=entry,
            )
            return item
        except Exception as e:
            logger.debug(f"[金十数据] 解析条目失败: {e}")
            return None

    # =============== WebSocket 实时模式 ===============

    async def start_realtime(self):
        """启动 WebSocket 实时订阅"""
        if self.mode != "websocket":
            await self.start_polling()
            return

        logger.info(f"[{self.source_name}] 启动 WebSocket 实时模式")
        self._running = True
        self._task = asyncio.create_task(self._ws_loop())

    async def _ws_loop(self):
        """WebSocket 主循环，自动重连"""
        try:
            import websockets
        except ImportError:
            logger.warning("[金十数据] 未安装 websockets 库，退化为轮询模式")
            await self.start_polling()
            return

        ws_url = self.WS_URLS[0]
        reconnect_delay = 2.0

        while self._running:
            try:
                logger.info(f"[{self.source_name}] 连接 WebSocket: {ws_url}")
                async with websockets.connect(
                    ws_url,
                    ping_interval=30,
                    ping_timeout=10,
                    additional_headers={
                        "Origin": "https://www.jin10.com",
                        "User-Agent": self.http.ua.random,
                    },
                ) as ws:
                    self._ws = ws
                    # 发送订阅消息（根据金十实际协议调整）
                    subscribe_msg = json.dumps({
                        "type": "subscribe",
                        "channel": "flash",
                    }, ensure_ascii=False)
                    await ws.send(subscribe_msg)
                    logger.info(f"[{self.source_name}] WebSocket 已连接")

                    # 接收消息
                    async for raw_msg in ws:
                        if not self._running:
                            break
                        await self._handle_ws_message(raw_msg)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning(f"[{self.source_name}] WebSocket 断开: {e}，{reconnect_delay}s 后重连")
                self._ws = None
                if self._running:
                    await asyncio.sleep(reconnect_delay)
                    reconnect_delay = min(reconnect_delay * 2, 60)  # 指数退避

    async def _handle_ws_message(self, raw_msg: str):
        """处理 WebSocket 消息"""
        try:
            msg = json.loads(raw_msg)
        except json.JSONDecodeError:
            # 心跳或非JSON消息
            logger.debug(f"[金十数据] 收到非JSON消息: {raw_msg[:100]}")
            return

        # 金十的 WS 消息格式可能有多种，尝试匹配常见结构
        msg_type = msg.get("type") or msg.get("action") or ""
        data = msg.get("data", msg)

        # 快讯推送
        if "flash" in str(msg_type).lower() or "id" in data:
            item = self._entry_to_item(data)
            if item and self.on_message:
                await self._safe_callback(item)
        elif msg_type == "ping" or msg.get("ping"):
            # 心跳响应
            if self._ws:
                try:
                    await self._ws.send(json.dumps({"type": "pong"}))
                except Exception:
                    pass
        else:
            logger.debug(f"[金十数据] 未知消息类型: {msg_type}")

    # =============== 财经日历 ===============

    async def fetch_calendar(self, date_str: Optional[str] = None) -> List[dict]:
        """抓取财经日历数据"""
        from datetime import datetime
        if not date_str:
            date_str = datetime.now().strftime("%Y-%m-%d")

        try:
            data = await self.http.get_json(
                self.CALENDAR_URL,
                params={"date": date_str},
                headers={"Referer": "https://rili.jin10.com/"},
            )
            return data if isinstance(data, list) else data.get("data", [])
        except Exception as e:
            logger.warning(f"[金十数据] 抓取财经日历失败: {e}")
            return []

    async def stop(self):
        self._running = False
        if self._ws:
            try:
                await self._ws.close()
            except Exception:
                pass
        await super().stop()
