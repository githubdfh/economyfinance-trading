"""
中国法定节假日 / 交易所休市日历。

数据来源优先级：
1. 上交所「年度休市安排」：https://www.sse.com.cn/disclosure/dealinstruc/closed/
2. 深交所通知公告：https://www.szse.cn/disclosure/notice/general/index.html
3. 国务院办公厅年度节假日安排（交易所尚未发布时的兜底）

说明：
- 交易所周末固定休市；即使国务院安排周末调休上班，A 股也不开市。
- 本模块只提供“非交易日”集合，周末仍由 is_trading_day 判断。
- 2026 年采用上交所 2026 年休市安排；
- 2027 年上交所/深交所年度安排尚未发布时，暂用国务院办公厅 2027 年安排，
  标记为 provisional，待交易所公告后替换。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Set

CST = timezone(timedelta(hours=8))


def _dates(values: Iterable[str]) -> Set[date]:
    return {date.fromisoformat(v) for v in values}


# 上交所 2026 年部分节假日休市安排（上证公告〔2025〕45号）
_2026 = _dates([
    # 元旦
    "2026-01-01", "2026-01-02", "2026-01-03",
    # 春节
    "2026-02-15", "2026-02-16", "2026-02-17", "2026-02-18", "2026-02-19",
    "2026-02-20", "2026-02-21", "2026-02-22", "2026-02-23",
    # 清明
    "2026-04-04", "2026-04-05", "2026-04-06",
    # 劳动节
    "2026-05-01", "2026-05-02", "2026-05-03", "2026-05-04", "2026-05-05",
    # 端午
    "2026-06-19", "2026-06-20", "2026-06-21",
    # 中秋
    "2026-09-25", "2026-09-26", "2026-09-27",
    # 国庆
    "2026-10-01", "2026-10-02", "2026-10-03", "2026-10-04",
    "2026-10-05", "2026-10-06", "2026-10-07",
])

# 国务院办公厅 2027 年部分节假日安排（国办发明电〔2026〕10号）
# 交易所年度休市通知尚未发布，先作为 provisional 兜底。
_2027 = _dates([
    # 元旦
    "2027-01-01", "2027-01-02", "2027-01-03",
    # 春节
    "2027-02-05", "2027-02-06", "2027-02-07", "2027-02-08", "2027-02-09",
    "2027-02-10", "2027-02-11", "2027-02-12", "2027-02-13",
    # 清明
    "2027-04-03", "2027-04-04", "2027-04-05",
    # 劳动节
    "2027-05-01", "2027-05-02", "2027-05-03", "2027-05-04", "2027-05-05",
    # 端午
    "2027-06-09",
    # 中秋
    "2027-09-15",
    # 国庆
    "2027-10-01", "2027-10-02", "2027-10-03", "2027-10-04",
    "2027-10-05", "2027-10-06", "2027-10-07",
])

_CALENDAR = {
    2026: {
        "source": "上交所 2026 年休市安排（上证公告〔2025〕45号）",
        "url": "https://www.sse.com.cn/disclosure/dealinstruc/closed/",
        "status": "official",
        "dates": _2026,
    },
    2027: {
        "source": "国务院办公厅 2027 年部分节假日安排（国办发明电〔2026〕10号）",
        "url": "https://www.gov.cn/zhengce/zhengceku/202611/content_7085102.htm",
        "status": "provisional",
        "dates": _2027,
    },
}


def calendar_info(year: int) -> dict:
    """返回某年的日历来源信息；无覆盖时返回空集合和 unknown。"""
    item = _CALENDAR.get(int(year))
    if not item:
        return {
            "year": int(year),
            "source": "",
            "url": "",
            "status": "unknown",
            "dates": set(),
        }
    return {"year": int(year), **item}


def non_trading_days_for(year: int) -> Set[date]:
    """返回某年法定节假日集合（周末不在此集合内）。"""
    return set(calendar_info(year)["dates"])


def load_non_trading_days(years: Iterable[int] | None = None) -> Set[date]:
    """
    加载本年 + 次年的法定节假日集合，供 calc_batch_window 使用。

    年份未覆盖时返回空集合，由调用方决定是否告警/回退。
    """
    if years is None:
        now = datetime.now(CST)
        years = (now.year, now.year + 1)
    result: Set[date] = set()
    for year in years:
        result |= non_trading_days_for(int(year))
    return result


def is_covered(year: int) -> bool:
    return int(year) in _CALENDAR
