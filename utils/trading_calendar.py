"""
交易日与批量抓取时间窗口工具

用途:
- 计算批量抓取时间窗口: 上一交易日收盘 ~ 今日开盘(或当前时刻)
- 提供窗口覆盖的逐日清单, 供按日回补(如金十 flash_YYYYMMDD.js)使用

相对旧版的优化点:
1. [周末/休市日截断缺陷修复] 旧版在非 include_weekend 分支无条件把窗口终点
   截断到"今日 open_time"。但周六/周日/节假日当天根本没有开盘时刻, 该截断会把
   当日已产生的资讯(如 22:04 的稿件)整段丢弃。修复后: 当运行日不是交易日时,
   即使 include_weekend=False, 窗口终点也自动延伸到当前时刻, 不再误截断。
2. [注释与实现一致] 周末模式此前注释写"上上周五收盘", 实现只回退 1 天(周五),
   现已修正注释, 并新增 iter_window_days 让调用方可自行决定回补多少天。
3. [接入可选节假日历] get_previous_trading_day 改为按交易日向前逐日回退,
   支持注入 non_trading_days(法定节假日/休市日集合), 可跨越国庆/春节等多日休市,
   避免窗口起点落在"伪交易日"导致更早的真实交易日被整段漏掉且永不回补。
   不注入时退化为纯工作日判断, 与旧版行为完全兼容。
4. [防死循环] 向前回退设有最大回退天数上限, 避免节假日历配置异常时无限循环。

向后兼容: calc_batch_window / get_previous_trading_day / format_ts 的既有签名与
默认返回均保持不变, 仅新增可选参数与新增函数。
"""
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, List, Optional, Set, Tuple

# 中国时区(东八区)
CST = timezone(timedelta(hours=8))

# 向前回退寻找上一交易日的最大天数(防节假日历异常导致死循环)
MAX_LOOKBACK_DAYS = 30


def _now_cst() -> datetime:
    """获取当前 CST 时间"""
    return datetime.now(CST)


def _to_date(value) -> date:
    """把 datetime/date 归一为 date"""
    return value.date() if isinstance(value, datetime) else value


def is_trading_day(
    dt,
    non_trading_days: Optional[Iterable] = None,
    weekend_as_trading: bool = False,
) -> bool:
    """
    判断给定日期是否为交易日。

    参数:
        dt: datetime 或 date
        non_trading_days: 法定节假日/休市日集合(元素可为 date 或 YYYY-MM-DD 字符串),
                          命中即视为非交易日。None/空 → 仅按周末判断。
        weekend_as_trading: True 时把周六/周日也视为交易日(极少用),
                            默认 False(周末非交易日)。
    """
    d = _to_date(dt)
    holidays = _normalize_days(non_trading_days)
    if d in holidays:
        return False
    if weekend_as_trading:
        return True
    return d.weekday() < 5  # 0-4 为周一至周五


def _normalize_days(days: Optional[Iterable]) -> Set[date]:
    """把 date / 'YYYY-MM-DD' 混合集合统一成 date 集合"""
    result: Set[date] = set()
    if not days:
        return result
    for item in days:
        if isinstance(item, datetime):
            result.add(item.date())
        elif isinstance(item, date):
            result.add(item)
        elif isinstance(item, str):
            result.add(datetime.strptime(item, "%Y-%m-%d").date())
        else:
            raise TypeError("non_trading_days 仅支持 date/datetime/'YYYY-MM-DD'")
    return result


def get_previous_trading_day(
    dt: datetime,
    non_trading_days: Optional[Iterable] = None,
) -> datetime:
    """
    获取上一个交易日(按交易日向前逐日回退, 支持跨多日休市)。

    仅按工作日判断(不传 non_trading_days)时:
        周一 -> 上周五 / 周二~周五 -> 前一天 / 周六 -> 周五 / 周日 -> 周五
    传入 non_trading_days 时: 继续向前跳过节假日, 直到命中真正的交易日。

    返回: 上一交易日当天 00:00(带 CST 时区)的 datetime
    """
    holidays = _normalize_days(non_trading_days)
    cursor = _to_date(dt)
    for _ in range(MAX_LOOKBACK_DAYS):
        cursor -= timedelta(days=1)
        if cursor in holidays:
            continue
        if cursor.weekday() < 5:  # 落在周一至周五且非节假日
            return datetime(cursor.year, cursor.month, cursor.day, tzinfo=CST)
    raise RuntimeError(
        "向前回退 %d 天仍未找到交易日, 请检查 non_trading_days 配置" % MAX_LOOKBACK_DAYS
    )


def calc_batch_window(
    close_time: str = "15:00",
    open_time: str = "09:30",
    now: Optional[datetime] = None,
    include_weekend: bool = False,
    non_trading_days: Optional[Iterable] = None,
) -> Tuple[float, float]:
    """
    计算批量抓取的时间窗口。

    参数:
        close_time: 收盘时间, 格式 "HH:MM"
        open_time: 开盘时间, 格式 "HH:MM"
        now: 当前时间(用于测试), 默认取当前 CST 时间
        include_weekend: 兼容保留的参数。修复后语义:
                         - 运行日是交易日: False -> 窗口终点截断到今日 open_time
                                                (开盘前批量任务); True 亦按交易日逻辑。
                         - 运行日不是交易日(周末/节假日): 无论 include_weekend 真假,
                           终点都延伸到 now(修复旧版把周末误截断到今日 open_time 的缺陷)。
        non_trading_days: 可选法定节假日集合, 供上一交易日回退与交易日判断使用。

    返回:
        (start_timestamp, end_timestamp) — Unix 时间戳(秒)
    """
    if now is None:
        now = _now_cst()

    close_h, close_m = map(int, close_time.split(":"))
    open_h, open_m = map(int, open_time.split(":"))

    today_is_trading = is_trading_day(now, non_trading_days)

    # 起点: 上一交易日收盘(始终由交易日回退决定, 支持跨休市)
    prev_trading_date = get_previous_trading_day(now, non_trading_days)
    prev_close = prev_trading_date.replace(
        hour=close_h, minute=close_m, second=0, microsecond=0
    )
    start_ts = prev_close.timestamp()

    if today_is_trading:
        # ── 交易日: 批量任务默认在开盘前跑, 终点截断到今日 open_time ──
        today_open = now.replace(hour=open_h, minute=open_m, second=0, microsecond=0)
        end_ts = today_open.timestamp()
    else:
        # ── 非交易日(周末/节假日): 无开盘时刻, 终点延伸到当前精确时刻 ──
        # (旧版在此处仍截断到 open_time, 会丢弃当日 open_time 之后的全部资讯)
        end_ts = now.replace(second=0, microsecond=0).timestamp()

    return start_ts, end_ts


def iter_window_days(
    start_ts: float,
    end_ts: float,
) -> List[date]:
    """
    返回时间窗口 [start, end] 覆盖的日历日列表(升序, 含首尾两天)。

    用途: 供按日历史文件逐日回补(如金十 flash_YYYYMMDD.js)。调用方可据此
    显式决定回补哪几天, 避免旧实现"从最新一天往前、遇当天未归档 404 即停"
    导致整段历史回补提前终止。
    """
    start_date = datetime.fromtimestamp(start_ts, CST).date()
    end_date = datetime.fromtimestamp(end_ts, CST).date()
    days: List[date] = []
    cursor = start_date
    while cursor <= end_date:
        days.append(cursor)
        cursor += timedelta(days=1)
    return days


def format_ts(ts: float) -> str:
    """格式化时间戳为可读字符串"""
    return datetime.fromtimestamp(ts, CST).strftime("%Y-%m-%d %H:%M:%S")
