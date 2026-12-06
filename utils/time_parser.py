"""
时间解析工具 - 兼容各种时间格式
"""
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from dateutil import parser as dateutil_parser

CST = timezone(timedelta(hours=8))


def parse_time(text: str, default_tz: timezone = CST) -> float:
    """
    解析各种时间字符串为 Unix 时间戳（秒）。

    支持的格式：
    - "2024-01-15 10:30:00"
    - "2024/01/15 10:30"
    - "2024-01-15T10:30:00+08:00"
    - "10:30"  (今天)
    - "刚刚" / "5分钟前" / "2小时前" / "1天前"
    - 毫秒时间戳字符串
    """
    if not text:
        return 0.0

    text = text.strip()

    # 纯数字时间戳
    if re.match(r"^\d{10}$", text):
        return float(text)
    if re.match(r"^\d{13}$", text):
        return float(text) / 1000.0

    # 中文相对时间
    now = time.time()
    if text == "刚刚" or text == "刚刚发布":
        return now

    m = re.match(r"(\d+)\s*秒前", text)
    if m:
        return now - int(m.group(1))
    m = re.match(r"(\d+)\s*分钟前", text)
    if m:
        return now - int(m.group(1)) * 60
    m = re.match(r"(\d+)\s*小时前", text)
    if m:
        return now - int(m.group(1)) * 3600
    m = re.match(r"(\d+)\s*天前", text)
    if m:
        return now - int(m.group(1)) * 86400

    # "今天 HH:MM" / "昨天 HH:MM"
    m = re.match(r"今天\s*(\d{1,2}):(\d{2})(?::(\d{2}))?", text)
    if m:
        h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
        dt = datetime.now(CST).replace(hour=h, minute=mi, second=s, microsecond=0)
        return dt.timestamp()

    m = re.match(r"昨天\s*(\d{1,2}):(\d{2})(?::(\d{2}))?", text)
    if m:
        h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
        dt = datetime.now(CST).replace(hour=h, minute=mi, second=s, microsecond=0) - timedelta(days=1)
        return dt.timestamp()

    # 只有时分 "10:30"
    if re.match(r"^\d{1,2}:\d{2}(:\d{2})?$", text):
        today = datetime.now(CST)
        parts = text.split(":")
        h, mi = int(parts[0]), int(parts[1])
        s = int(parts[2]) if len(parts) > 2 else 0
        dt = today.replace(hour=h, minute=mi, second=s, microsecond=0)
        return dt.timestamp()

    # 通用解析
    try:
        dt = dateutil_parser.parse(text, fuzzy=True)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=default_tz)
        return dt.timestamp()
    except Exception:
        return 0.0
