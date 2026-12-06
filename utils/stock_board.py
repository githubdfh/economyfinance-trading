"""
股票板块分类工具

根据股票代码判断所属板块：
- 主板（沪市）：600、601、603、605 等 60 开头
- 主板（深市）：000、001 开头
- 创业板：300、301 等 30 开头
- 科创板：688 等 68 开头
- 北交所：8 开头（83、87 等）、4 开头（43 等）
- 港股：5 位数字代码（带 .HK 后缀或 5 位纯数字）
"""
import re
from typing import List, Tuple


# 港股代码格式：5位数字，或以.HK结尾
_HK_CODE_RE = re.compile(r'^\d{5}$|^\d{4,5}\.HK$', re.IGNORECASE)


def get_stock_board(code: str) -> str:
    """
    判断股票所属板块。

    返回:
        'main'    — 主板（沪市/深市）
        'gem'     — 创业板
        'star'    — 科创板
        'bse'     — 北交所
        'hk'      — 港股
        'unknown' — 未知
    """
    if not code:
        return 'unknown'

    code = code.strip().upper()

    # 港股判断
    if _HK_CODE_RE.match(code) or '.HK' in code:
        return 'hk'

    # 去掉可能的市场前缀，只取数字部分
    digits = re.sub(r'[^0-9]', '', code)

    if not digits:
        return 'unknown'

    # 6位 A 股代码
    if len(digits) == 6:
        prefix = digits[:2]
        prefix3 = digits[:3]

        # 科创板：688、689
        if prefix == '68':
            return 'star'

        # 创业板：300、301
        if prefix == '30':
            return 'gem'

        # 北交所：8开头、4开头
        if digits[0] in ('8', '4'):
            return 'bse'

        # 沪市主板：600、601、603、605
        if prefix == '60':
            return 'main'

        # 深市主板：000、001
        if prefix == '00' and prefix3 not in ('002', '003'):
            return 'main'

        # 中小板（已并入主板，002、003 也算主板）
        if prefix3 in ('002', '003'):
            return 'main'

        return 'unknown'

    # 5 位 → 港股
    if len(digits) == 5:
        return 'hk'

    # 4 位 → 可能是港股
    if len(digits) == 4:
        return 'hk'

    return 'unknown'


def has_mainland_stocks(codes: List[str]) -> bool:
    """
    股票列表中是否包含 A 股主板股票（不含创业板、科创板、北交所）。
    用于判断资讯是否为"有效资讯"。
    """
    if not codes:
        return False

    for code in codes:
        board = get_stock_board(code)
        if board == 'main':
            return True

    return False


def is_all_non_main(codes: List[str]) -> bool:
    """
    判断股票列表是否全部都是非主板（港股/创业板/科创板/北交所/未知）。

    注意：空列表也算"没有主板股票"，但调用方需要自己判断空列表的情况。
    """
    if not codes:
        return True

    for code in codes:
        board = get_stock_board(code)
        if board == 'main':
            return False

    return True


def filter_news_by_stocks(codes: List[str]) -> bool:
    """
    判断一条资讯是否有效（是否有 A 股主板关联股票）。

    规则：
    - 有关联股票，但全是港股/创业板/科创板/北交所 → 无效，返回 False
    - 有主板股票 → 有效，返回 True
    - 没有关联股票 → 有效（保留，因为资讯可能重要只是没提取到代码），返回 True

    返回 True = 保留，False = 过滤
    """
    if not codes:
        # 没有关联股票的资讯保留（可能是宏观/行业资讯）
        return True

    return has_mainland_stocks(codes)
