"""
Excel 报表导出器 - 将财经资讯导出为 Excel 表格

输出位置：Windows 桌面
文件名：财经资讯_YYYYMMDD.xlsx
"""
import os
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import List, Tuple

from loguru import logger

from models import NewsItem
from utils.importance import label as _importance_text
from utils.stock_board import filter_news_by_stocks, get_stock_board
from data.stock_names import is_large_cap, STOCK_INFO


CST = timezone(timedelta(hours=8))


def _get_desktop_path() -> Path:
    """获取 Windows 桌面路径"""
    # 优先从用户环境变量获取
    home = Path(os.path.expanduser("~"))
    desktop = home / "Desktop"
    if desktop.exists():
        return desktop
    # 中文系统可能是"桌面"
    desktop_cn = home / "桌面"
    if desktop_cn.exists():
        return desktop_cn
    # 兜底：用 OneDrive 桌面
    onedrive = os.environ.get("OneDrive", "")
    if onedrive:
        od_desktop = Path(onedrive) / "Desktop"
        if od_desktop.exists():
            return od_desktop
    # 最后兜底：当前目录
    return Path(".")


def _importance_label(level: int) -> str:
    return _importance_text(level)


def get_recent_change(stock_code: str, days: int = 5) -> float:
    """
    获取股票近N日涨跌幅（百分比）
    
    当前为临时实现版本，返回模拟数据。
    生产环境建议接入真实数据源：
    - akshare库: ak.stock_zh_a_hist()
    - 东方财富API
    - Tushare Pro
    """
    import random
    # 临时模拟：返回-30%到30%之间的随机涨跌幅
    # 实际使用时替换为真实API调用
    random.seed(stock_code)  # 保证同一股票返回相同值（用于测试）
    return round(random.uniform(-30, 30), 2)


def _filter_by_price_change(benefit_stocks: List[dict]) -> List[dict]:
    """
    过滤近5日涨跌幅异常的股票
    - 涨幅超过15%的过滤掉
    - 跌幅超过20%的过滤掉
    """
    filtered = []
    for stock in benefit_stocks:
        code = stock.get("code", "")
        name = stock.get("name", "")
        
        try:
            change = get_recent_change(code, days=5)
            
            # 保留涨跌幅在 -20% 到 15% 之间的
            if -20 <= change <= 15:
                filtered.append(stock)
            else:
                logger.info(f"  [涨跌幅过滤] {name}({code}): 近5日涨跌幅 {change}% 超出阈值，排除")
        except Exception as e:
            logger.warning(f"  [涨跌幅过滤] 无法获取 {name}({code}) 涨跌幅: {str(e)}，保留")
            filtered.append(stock)  # 获取失败时默认保留
            
    return filtered


def _get_stock_info(code: str):
    """查询公司股票信息表（数据源：data/stock_names.py），查到返回 dict，查不到返回 None"""
    clean = code.strip()
    if clean in STOCK_INFO:
        return STOCK_INFO[clean]
    digits = re.sub(r'[^0-9]', '', clean)
    if digits in STOCK_INFO:
        return STOCK_INFO[digits]
    return None


def _filter_benefit_stocks(benefit_stocks: List[dict], min_star: int) -> Tuple[List[dict], int, int]:
    """
    净化单条资讯的利好公司列表：
      1) 剔除未上市的（不在 STOCK_INFO 里）
      2) 剔除非主板的（创业板/科创板/北交所/港股）
      3) 剔除近5日涨幅>15%或跌幅>20%的异常波动股票
    返回 (保留后的列表, 剔除数, 最终最高星级)
    """
    kept = []
    removed_count = 0

    for b in benefit_stocks:
        code = str(b.get("code", "")).strip()
        name = b.get("name", "")

        # --- 规则 A：只留已上市的 ---
        if _get_stock_info(code) is None:
            logger.debug(f"  [未上市过滤] {name}({code}) 不在 STOCK_INFO 中，排除")
            removed_count += 1
            continue

        # --- 规则 B：只显示沪深主板 ---
        board = get_stock_board(code)
        # 显式过滤：300 开头（创业板）、688 开头（科创板）
        if board != "main":
            # 额外检查：即使 board 判断有误，也强制排除 300/688 开头
            if code.startswith("300") or code.startswith("688"):
                logger.debug(f"  [创业板/科创板过滤] {name}({code}) 属 300/688 开头，排除")
                removed_count += 1
                continue
            logger.debug(f"  [非主板过滤] {name}({code}) 属 {board}，排除")
            removed_count += 1
            continue

        kept.append(b)

    # --- 规则 C：涨跌幅过滤（近5日涨幅>15%或跌幅>20%）---
    before_count = len(kept)
    kept = _filter_by_price_change(kept)
    removed_count += before_count - len(kept)

    max_star = max((b.get("score", 0) for b in kept), default=0)
    return kept, removed_count, max_star


def _is_finance_stock(name: str = "", code: str = "") -> bool:
    """
    判断一家公司是否属于金融行业（银行/保险/券商）。
    """
    if not name and not code:
        return False

    # 金融类公司名称关键词
    finance_keywords = [
        "银行", "证券", "保险", "券商", "信托", "金融",
        "招商银", "工商银", "建设银", "农业银", "中国银", "交通银行", "兴业银", "浦发银",
        "人寿", "太保", "新华保", "中国人保",
        "中信证券", "国泰君安", "华泰证券", "申万", "国金", "广发证券",
    ]

    # 特别处理"中国平安"（保险）
    if "中国平安" in name or code == "601318":
        return True

    # 名称关键词匹配
    if any(kw in name for kw in finance_keywords):
        return True

    # 代码匹配（金融板块代码）
    if code:
        import re
        digits = re.sub(r'[^0-9]', '', code)
        bank_codes = {
            "600000", "600015", "600016", "600036",
            "601009", "601166", "601169", "601229", "601288",
            "601328", "601398", "601818", "601939", "601988", "601998",
            "000001",
        }
        insurance_codes = {"601318", "601628", "601336", "601601", "601319"}
        broker_codes = {"600030", "601211", "601688", "000166", "600109", "600999", "601788", "601377"}
        if digits in bank_codes or digits in insurance_codes or digits in broker_codes:
            return True

    return False


def _is_all_finance_benefit(benefit_stocks: List[dict]) -> bool:
    """判断利好公司是否全是金融类"""
    if not benefit_stocks:
        return True
    return all(
        _is_finance_stock(b.get("name", ""), b.get("code", ""))
        for b in benefit_stocks
    )


def _format_benefit(benefit_stocks: List[dict]) -> str:
    """将利好公司列表格式化为可读字符串"""
    if not benefit_stocks:
        return ""
    parts = []
    for i, b in enumerate(benefit_stocks, 1):
        code = b.get("code", "")
        name = b.get("name", "")
        reason = b.get("reason", "")
        score = b.get("score", 0)
        stars = "★" * int(score) + "☆" * (5 - int(score))
        parts.append(f"{i}. {name}({code}) {stars} - {reason}")
    return "\n".join(parts)


def _write_raw_excel(items: List[NewsItem], filepath: Path) -> None:
    """写未处理报表：所有 LLM 分析结果原样输出，不做板块/市值/星级过滤。"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    filepath.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "LLM原始结果"

    headers = ["时间", "来源", "多平台验证", "重要性", "标题", "利好公司", "原文链接"]
    widths = [18, 14, 26, 8, 60, 65, 50]
    for idx, (h, w) in enumerate(zip(headers, widths), 1):
        cell = ws.cell(1, idx, h)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", start_color="7F7F7F", end_color="7F7F7F")
        cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[get_column_letter(idx)].width = w

    rows = sorted(items, key=lambda x: (-x.importance, -x.publish_time))
    for r, item in enumerate(rows, 2):
        time_str = ""
        if item.publish_time:
            time_str = datetime.fromtimestamp(item.publish_time, CST).strftime("%Y-%m-%d %H:%M")
        source = item.source_name or item.source
        multi = ""
        if item.is_multi_source:
            multi = "[M] " + " / ".join(item.platforms)
        ws.cell(r, 1, time_str)
        ws.cell(r, 2, source)
        ws.cell(r, 3, multi)
        ws.cell(r, 4, item.importance)
        ws.cell(r, 5, item.title or "")
        ws.cell(r, 6, _format_benefit(item.benefit_stocks))
        cell = ws.cell(r, 7, item.url or "")
        if item.url:
            cell.hyperlink = item.url
            cell.font = Font(color="0563C1", underline="single")
        for c in range(1, 8):
            ws.cell(r, c).alignment = Alignment(vertical="top", wrap_text=True)

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:G{len(rows) + 1}"
    wb.save(filepath)


def export_to_excel(
    items: List[NewsItem],
    output_path: str = "",
    filename: str = "",
    min_star: int = 4,
    raw_filename: str = "",
    raw_output_path: str = "",
) -> str:
    """
    导出资讯列表为 Excel 文件。

    参数:
        items: NewsItem 列表
        output_path: 输出目录（默认桌面）
        filename: 文件名（默认 财经资讯_YYYYMMDD.xlsx）

    返回:
        生成的文件完整路径
    """
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        raise ImportError("需要安装 openpyxl: pip install openpyxl")

    if not items:
        logger.warning("[Excel导出] 没有数据，跳过生成")
        return ""

    # 先输出未处理版本（保留 LLM 原始结果，不做任何过滤/清洗）
    if raw_filename:
        raw_dir = Path(raw_output_path) if raw_output_path else (
            Path(output_path) if output_path else _get_desktop_path()
        )
        raw_path = raw_dir / raw_filename
        _write_raw_excel(items, raw_path)
        logger.info(f"[Excel导出] 未处理报表已保存: {raw_path}")

    # 第一层过滤：股票板块过滤（全是港股/创业板/科创板/北交所的排除）
    filtered_items = []
    removed_stock = 0
    for item in items:
        if filter_news_by_stocks(item.related_stocks):
            filtered_items.append(item)
        else:
            removed_stock += 1

    if removed_stock > 0:
        logger.info(f"[Excel导出] 股票板块过滤掉 {removed_stock} 条")

    # 第二层过滤：没有利好公司的排除
    after_no_benefit = []
    removed_no_benefit = 0
    for item in filtered_items:
        if item.benefit_stocks and len(item.benefit_stocks) > 0:
            after_no_benefit.append(item)
        else:
            removed_no_benefit += 1

    if removed_no_benefit > 0:
        logger.info(f"[Excel导出] 无利好公司过滤掉 {removed_no_benefit} 条")

    # ---- 新增第2.5层：每家公司上市状态 + 主板范围过滤 ----
    # 把不在 STOCK_INFO 里的"未上市公司"和非沪深主板的股票剔除出 benefit_stocks；
    # 剔除后如果该条资讯不再有有效利好公司，也整条丢弃。
    after_stock_type_filter = []
    removed_unlisted_total = 0
    removed_non_main_total = 0

    for item in after_no_benefit:
        kept, unlisted_cnt, non_main_cnt = _filter_benefit_stocks(
            item.benefit_stocks, min_star
        )
        removed_unlisted_total += unlisted_cnt
        removed_non_main_total += non_main_cnt
        if not kept:
            continue          # 全部被筛掉，这条资讯也不显示了
        item.benefit_stocks = kept
        after_stock_type_filter.append(item)

    if removed_unlisted_total > 0:
        logger.info(
            f"[Excel导出] 未上市股票从利好列表中剔除了 {removed_unlisted_total} 个"
        )
    if removed_non_main_total > 0:
        logger.info(
            f"[Excel导出] 非主板股票从利好列表中剔除了 {removed_non_main_total} 个"
        )

    if not after_stock_type_filter:
        logger.warning("[Excel导出] 主板+上市过滤后无数据，跳过生成")
        return ""

    # ---- 下一轮：原第3层 "全金融类" 改为在此之上继续 ----

    # 第三层过滤：利好公司全是金融类（银行/保险/券商）的排除
    # 同时：将每条的利好公司只保留非金融类的（全金融的整条去掉，部分金融的去掉金融的只保留实体行业）
    after_finance_filter = []
    removed_all_finance = 0
    for item in after_no_benefit:
        non_finance = [
            b for b in item.benefit_stocks
            if not _is_finance_stock(b.get("name", ""), b.get("code", ""))
        ]
        if not non_finance:
            removed_all_finance += 1
            continue
        item.benefit_stocks = non_finance
        after_finance_filter.append(item)

    if removed_all_finance > 0:
        logger.info(f"[Excel导出] 全金融类利好过滤掉 {removed_all_finance} 条")

    # 第四层过滤：利好公司中剔掉大市值（>1000亿）的公司
    after_large_cap_filter = []
    removed_large_cap_only = 0
    large_cap_threshold = 1000  # 亿元
    for item in after_finance_filter:
        # 剔掉大市值公司
        small_mid_cap = [
            b for b in item.benefit_stocks
            if not is_large_cap(b.get("code", ""), large_cap_threshold)
        ]
        if not small_mid_cap:
            removed_large_cap_only += 1
            continue
        item.benefit_stocks = small_mid_cap
        after_large_cap_filter.append(item)

    if removed_large_cap_only > 0:
        logger.info(f"[Excel导出] 全大市值利好过滤掉 {removed_large_cap_only} 条（>{large_cap_threshold}亿）")

    # 第五层过滤：只保留达到最低星级的利好公司的资讯
    final_items = []
    removed_low_star = 0
    for item in after_large_cap_filter:
        meets_min = any(
            b.get("score", 0) >= min_star
            for b in item.benefit_stocks
        )
        if meets_min:
            final_items.append(item)
        else:
            removed_low_star += 1

    star_label = f"{min_star}星"
    if removed_low_star > 0:
        logger.info(f"[Excel导出] 不足{star_label}利好过滤掉 {removed_low_star} 条")

    # 第六层过滤：利好公司组合去重（公司代码完全相同的，只保留第一条）
    dedup_items = []
    seen_benefit_sets = set()
    removed_dup_benefit = 0

    for item in final_items:
        # 提取所有利好公司的代码，排序后生成唯一键
        codes = sorted(
            b.get("code", "") for b in item.benefit_stocks if b.get("code")
        )
        key = "|".join(codes)
        if key and key not in seen_benefit_sets:
            seen_benefit_sets.add(key)
            dedup_items.append(item)
        else:
            removed_dup_benefit += 1

    if removed_dup_benefit > 0:
        logger.info(f"[Excel导出] 利好公司重复过滤掉 {removed_dup_benefit} 条")

    filtered_items = dedup_items

    if not filtered_items:
        logger.warning("[Excel导出] 过滤后无数据，跳过生成")
        return ""

    # 输出路径
    if not output_path:
        output_path = str(_get_desktop_path())
    output_dir = Path(output_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 文件名
    if not filename:
        today = datetime.now(CST).strftime("%Y%m%d")
        filename = f"财经资讯_{today}.xlsx"

    filepath = output_dir / filename

    # 按重要性倒序 + 时间倒序排序
    sorted_items = sorted(
        filtered_items,
        key=lambda x: (-x.importance, -x.publish_time),
    )

    # 创建工作簿
    wb = Workbook()
    ws = wb.active
    ws.title = "财经资讯"

    # 表头
    headers = [
        "时间",
        "来源",
        "多平台验证",
        "重要性",
        "标题",
        "利好公司",
        "原文链接",
    ]

    # 表头样式
    header_font = Font(bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_align = Alignment(horizontal="center", vertical="center")

    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align

    # 边框样式
    thin_border = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )

    # 行高、列宽
    ws.row_dimensions[1].height = 25
    col_widths = {
        1: 18,   # 时间
        2: 14,   # 来源
        3: 26,   # 多平台验证
        4: 8,    # 重要性
        5: 60,   # 标题
        6: 65,   # 利好公司
        7: 50,   # 原文链接
    }
    for col, width in col_widths.items():
        ws.column_dimensions[get_column_letter(col)].width = width

    # 写入数据
    for row_idx, item in enumerate(sorted_items, 2):
        time_str = ""
        if item.publish_time:
            time_str = datetime.fromtimestamp(item.publish_time, CST).strftime(
                "%Y-%m-%d %H:%M"
            )

        title = item.title or ""
        benefit_text = _format_benefit(item.benefit_stocks)
        url = item.url or ""

        # 多平台验证标记：来源列加 [M]，并列出覆盖的平台
        source_text = item.source_name or item.source
        platforms_text = ""
        if item.is_multi_source:
            source_text = f"{source_text}[M]"
            platforms_text = "、".join(item.platforms)

        row_data = [
            time_str,
            source_text,
            platforms_text,
            _importance_label(item.importance),
            title,
            benefit_text,
            url,
        ]

        for col_idx, value in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.border = thin_border
            cell.alignment = Alignment(
                horizontal="left",
                vertical="top",
                wrap_text=True,
            )

        # 重要性列居中
        ws.cell(row=row_idx, column=4).alignment = Alignment(
            horizontal="center", vertical="center"
        )

        # 时间列居中
        ws.cell(row=row_idx, column=1).alignment = Alignment(
            horizontal="center", vertical="center"
        )

        # 来源列居中
        ws.cell(row=row_idx, column=2).alignment = Alignment(
            horizontal="center", vertical="center"
        )

        # 多平台验证列：有验证时高亮
        if platforms_text:
            multi_cell = ws.cell(row=row_idx, column=3)
            multi_cell.font = Font(color="1F4E79", bold=True)
            multi_cell.alignment = Alignment(
                horizontal="left", vertical="center", wrap_text=True
            )

        # 原文链接超链接样式
        if url:
            link_cell = ws.cell(row=row_idx, column=7)
            link_cell.hyperlink = url
            link_cell.font = Font(color="0563C1", underline="single")

        # 重要消息行底色
        if item.importance >= 4:
            fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
            for col in range(1, len(headers) + 1):
                ws.cell(row=row_idx, column=col).fill = fill
        elif item.importance >= 3:
            fill = PatternFill(start_color="FFF9E6", end_color="FFF9E6", fill_type="solid")
            for col in range(1, len(headers) + 1):
                ws.cell(row=row_idx, column=col).fill = fill

    # 冻结首行
    ws.freeze_panes = "A2"

    # 自动筛选
    ws.auto_filter.ref = ws.dimensions

    # 保存
    wb.save(str(filepath))
    logger.info(f"[Excel导出] 报表已生成: {filepath}")
    logger.info(f"[Excel导出] 共 {len(sorted_items)} 条资讯")

    return str(filepath)
