"""
内容可读性过滤：在入库/去重前丢弃 VIP、付费、登录后可见等不可读条目。

设计原则：
- 只过滤“确定不可读”的，不因为标题短/正文少就丢；
- 先看 raw_data 的 VIP/lock 字段，再看标题/正文/URL 的明确标记；
- 过滤发生在 scheduler.handle_message()，实时/批量模式共用。
"""
from __future__ import annotations

import re
from typing import Tuple

VIP_TEXT = re.compile(
    r"(VIP|vip|会员专享|专享|付费阅读|付费专栏|付费内容|付费后查看|"
    r"仅限会员|解锁全文|订阅后查看|登录后查看|请升级APP后查看|升级至最新版本解锁|"
    r"付费文章|优惠券|购买VIP|VIP用户专享)"
)
VIP_RAW_KEYS = (
    "vip_title", "vip_desc", "vip_level", "is_vip", "is_paid",
    "paywall", "lock", "is_lock",
)

# 财联社列表 API 不会直接给 vip/lock 字段，但专题/付费文章用特殊 type。
# -1 是普通快讯；其余类型是专题、活动、付费研报类，统一按不可读过滤。
CLS_SPECIAL_TYPES = {20013, 20015, 20021, 20022, 20023, 20026, 20072, 20087, 20091}


def is_unreadable(item) -> Tuple[bool, str]:
    """返回 (是否不可读, 原因)。item 为 NewsItem。"""
    raw = item.raw_data or {}

    if item.source == "cls":
        try:
            cls_type = int(raw.get("type"))
        except (TypeError, ValueError):
            cls_type = None
        if cls_type in CLS_SPECIAL_TYPES:
            return True, f"财联社专题/付费类型 type={cls_type}"

    for key in VIP_RAW_KEYS:
        value = raw.get(key)
        if value:
            return True, f"raw_data.{key}={value!r}"

    text = f"{item.title or ''} {item.content or ''}"
    m = VIP_TEXT.search(text)
    if m:
        return True, f"标题/正文命中 VIP 标记: {m.group(1)}"

    url = (item.url or "").lower()
    if "/vip/" in url or "paywall" in url or "premium" in url:
        return True, f"URL 命中付费/VIP 路径: {url[:120]}"

    if not (item.title or "").strip() and not (item.content or "").strip():
        return True, "标题和正文均为空"

    return False, ""
