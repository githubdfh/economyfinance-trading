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

import json
import re
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Set

CST = timezone(timedelta(hours=8))
SSE_CLOSED_URL = "https://www.sse.com.cn/disclosure/dealinstruc/closed/"
CACHE_PATH = Path(__file__).resolve().parent.parent / "output" / ".calendar_check.json"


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


def parse_latest_year(html: str) -> int | None:
    """从交易所休市安排页面提取最大的年份。"""
    years = [int(x) for x in re.findall(r"(\d{4})\s*年\s*休市安排", html or "")]
    return max(years) if years else None


def check_official_update(timeout: float = 10.0) -> dict:
    """
    检查交易所官方页面是否发布了内置表未覆盖的年度安排。

    只读检查，不自动改表；发现新年度时由人或 Agent 确认后更新。
    """
    req = urllib.request.Request(
        SSE_CLOSED_URL,
        headers={"User-Agent": "Mozilla/5.0 (compatible; news-calendar-check/1.0)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            html = resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        return {"ok": False, "error": str(e)[:200], "checked_at": time.time()}

    latest = parse_latest_year(html)
    if latest is None:
        return {"ok": False, "error": "页面未找到年度休市安排", "checked_at": time.time()}

    info = calendar_info(latest)
    needs_update = info["status"] != "official"
    return {
        "ok": True,
        "latest_year": latest,
        "status": info["status"],
        "source": info["source"],
        "needs_update": needs_update,
        "checked_at": time.time(),
    }


def check_official_update_cached(
    cache_path: Path = CACHE_PATH,
    ttl_hours: float = 24.0,
    timeout: float = 10.0,
) -> dict:
    """每天最多检查一次；失败也缓存，避免每次运行都等网络。"""
    try:
        if cache_path.exists():
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            age = time.time() - float(data.get("checked_at") or 0)
            if age < ttl_hours * 3600:
                return data
    except Exception:
        pass

    result = check_official_update(timeout=timeout)
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="检查交易所官方休市日历")
    parser.add_argument("--no-cache", action="store_true", help="忽略 24h 缓存")
    args = parser.parse_args()
    result = check_official_update() if args.no_cache else check_official_update_cached()
    print(json.dumps(result, ensure_ascii=False, indent=2))
