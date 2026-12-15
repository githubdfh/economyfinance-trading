"""
Excel 报表导出器 - 将财经资讯导出为 Excel 表格

输出位置：Windows 桌面
文件名：财经资讯_YYYYMMDD.xlsx
"""
import os
import re
import time
import uuid
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from loguru import logger

from models import NewsItem
from utils.importance import color as _importance_color
from utils.importance import label as _importance_text
from utils.stock_board import filter_news_by_stocks, get_stock_board
from data.stock_names import is_large_cap, STOCK_INFO


CST = timezone(timedelta(hours=8))


def _safe_save_workbook(
    wb, filepath, protect_shrink: bool = False
) -> str:
    """原子保存；目标被 Excel 占用时自动改存 *_locked_HHMMSS.xlsx。"""
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    if protect_shrink and path.exists():
        try:
            from openpyxl import load_workbook
            old = load_workbook(path, read_only=True)
            old_rows = old.active.max_row
            old.close()
            if old_rows > wb.active.max_row:
                alt = path.with_name(
                    f"{path.stem}_partial_{datetime.now().strftime('%H%M%S')}.xlsx"
                )
                logger.warning(
                    f"[Excel导出] 新报表行数 {wb.active.max_row} 少于旧文件 {old_rows}，"
                    f"改存: {alt}"
                )
                path = alt
        except (OSError, PermissionError):
            # 旧文件读不了（被占用）时不阻断保存，走 locked 降级
            pass
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    wb.save(tmp)
    for attempt in range(6):
        try:
            os.replace(tmp, path)
            return str(path)
        except PermissionError:
            if attempt == 5:
                alt = path.with_name(
                    f"{path.stem}_locked_{datetime.now().strftime('%H%M%S')}.xlsx"
                )
                os.replace(tmp, alt)
                logger.warning(f"[Excel导出] 目标文件被占用，已改存: {alt}")
                return str(alt)
            time.sleep(0.3 * (attempt + 1))
    return str(path)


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


def _get_stock_info(code: str):
    """查询公司股票信息表（数据源：data/stock_names.py），查到返回 dict，查不到返回 None"""
    clean = code.strip()
    if clean in STOCK_INFO:
        return STOCK_INFO[clean]
    digits = re.sub(r'[^0-9]', '', clean)
    if digits in STOCK_INFO:
        return STOCK_INFO[digits]
    return None


def _filter_benefit_stocks(
    benefit_stocks: List[dict], min_star: int
) -> Tuple[List[dict], int, int, int]:
    """
    净化单条资讯的利好公司列表：
      1) 剔除未上市的（不在 STOCK_INFO 里）
      2) 剔除非主板的（创业板/科创板/北交所/港股）
    返回 (保留后的列表, 未上市剔除数, 非主板剔除数, 最终最高星级)
    """
    kept = []
    removed_unlisted = 0
    removed_non_main = 0

    for b in benefit_stocks:
        code = str(b.get("code", "")).strip()
        name = b.get("name", "")

        # --- 规则 A：只留已上市的 ---
        if _get_stock_info(code) is None:
            logger.debug(f"  [未上市过滤] {name}({code}) 不在 STOCK_INFO 中，排除")
            removed_unlisted += 1
            continue

        # --- 规则 B：只显示沪深主板 ---
        board = get_stock_board(code)
        # 显式过滤：300 开头（创业板）、688 开头（科创板）
        if board != "main":
            # 额外检查：即使 board 判断有误，也强制排除 300/688 开头
            if code.startswith("300") or code.startswith("688"):
                logger.debug(f"  [创业板/科创板过滤] {name}({code}) 属 300/688 开头，排除")
                removed_non_main += 1
                continue
            logger.debug(f"  [非主板过滤] {name}({code}) 属 {board}，排除")
            removed_non_main += 1
            continue

        kept.append(b)

    max_star = max((b.get("score", 0) for b in kept), default=0)
    return kept, removed_unlisted, removed_non_main, max_star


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


def _write_raw_excel(
    items: List[NewsItem], filepath: Path, protect_shrink: bool = False
) -> str:
    """写未处理报表：所有 LLM 分析结果原样输出，不做板块/市值/星级过滤。"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    filepath.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "LLM原始结果"

    include_w = any(getattr(x, "info_weight_band", "") for x in items)
    headers = ["发布时间", "来源", "标题", "内容", "重要性"]
    widths = [18, 14, 50, 80, 8]
    if include_w:
        headers.append("信息权重")
        widths.append(12)
    headers += ["利好", "URL"]
    widths += [65, 50]
    header_font = Font(bold=True, color="FFFFFF", name="微软雅黑")
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )
    for idx, (h, w) in enumerate(zip(headers, widths), 1):
        cell = ws.cell(1, idx, h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = thin_border
        ws.column_dimensions[get_column_letter(idx)].width = w
    ws.row_dimensions[1].height = 25

    rows = sorted(items, key=lambda x: (-x.importance, -(x.info_weight or 0), -x.publish_time))
    for r, item in enumerate(rows, 2):
        time_str = ""
        if item.publish_time:
            time_str = datetime.fromtimestamp(item.publish_time, CST).strftime("%Y-%m-%d %H:%M:%S")
        source = item.source_name or item.source
        if item.is_multi_source:
            source = f"{source}[M]"
        ws.cell(r, 1, time_str)
        ws.cell(r, 2, source)
        ws.cell(r, 3, item.title or "")
        ws.cell(r, 4, item.content or "")
        ws.cell(r, 5, _importance_text(item.importance))
        col = 6
        if include_w:
            band = getattr(item, "info_weight_band", "")
            score = getattr(item, "info_weight", 0) or 0
            ws.cell(r, col, f"{band} {float(score):.0f}" if band else "")
            col += 1
        ws.cell(r, col, _format_benefit(item.benefit_stocks))
        col += 1
        cell = ws.cell(r, col, item.url or "")
        if item.url:
            cell.hyperlink = item.url
            cell.font = Font(color="0563C1", underline="single")
        for c in range(1, len(headers) + 1):
            cell = ws.cell(r, c)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = thin_border
        importance_cell = ws.cell(r, 5)
        fill_color = _importance_color(item.importance)
        importance_cell.fill = PatternFill(
            start_color=fill_color, end_color=fill_color, fill_type="solid"
        )
        importance_cell.alignment = Alignment(horizontal="center", vertical="center")

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"
    saved = _safe_save_workbook(wb, filepath, protect_shrink=protect_shrink)
    wb.close()
    return saved


def export_to_excel(
    items: List[NewsItem],
    output_path: str = "",
    filename: str = "",
    min_star: int = 4,
    raw_filename: str = "",
    raw_output_path: str = "",
    stats_out: Optional[Dict] = None,
    filter_cfg: Optional[Dict] = None,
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
        if stats_out is not None:
            stats_out.update({"input": 0, "final": 0})
        return ""
    stats = stats_out if stats_out is not None else {}
    stats.update({"input": len(items), "raw": len(items)})
    filter_cfg = filter_cfg or {}
    exclude_finance = bool(filter_cfg.get("exclude_finance", True))
    large_cap_threshold = float(filter_cfg.get("large_cap_threshold", 1000) or 0)
    log_filtered_companies = bool(filter_cfg.get("log_filtered_companies", True))
    protect_shrink = bool(filter_cfg.get("protect_shrink", True))

    # 先输出未处理版本（保留 LLM 原始结果，不做任何过滤/清洗）
    if raw_filename:
        raw_dir = Path(raw_output_path) if raw_output_path else (
            Path(output_path) if output_path else _get_desktop_path()
        )
        raw_path = raw_dir / raw_filename
        saved_raw = _write_raw_excel(items, raw_path, protect_shrink=protect_shrink)
        logger.info(f"[Excel导出] 未处理报表已保存: {saved_raw}")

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
    stats["removed_stock"] = removed_stock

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
    stats["removed_no_benefit"] = removed_no_benefit

    # ---- 新增第2.5层：每家公司上市状态 + 主板范围过滤 ----
    # 把不在 STOCK_INFO 里的"未上市公司"和非沪深主板的股票剔除出 benefit_stocks；
    # 剔除后如果该条资讯不再有有效利好公司，也整条丢弃。
    after_stock_type_filter = []
    removed_unlisted_total = 0
    removed_non_main_total = 0

    for item in after_no_benefit:
        kept, unlisted_cnt, non_main_cnt, _max_star = _filter_benefit_stocks(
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
    stats["removed_unlisted"] = removed_unlisted_total
    if removed_non_main_total > 0:
        logger.info(
            f"[Excel导出] 非主板股票从利好列表中剔除了 {removed_non_main_total} 个"
        )
    stats["removed_non_main"] = removed_non_main_total

    if not after_stock_type_filter:
        logger.warning("[Excel导出] 主板+上市过滤后无数据，跳过生成")
        stats["final"] = 0
        return ""

    # ---- 下一轮：原第3层 "全金融类" 改为在此之上继续 ----

    # 第三层过滤：金融类（可开关）
    finance_counts = Counter()
    finance_titles = []
    removed_all_finance = 0
    if exclude_finance:
        after_finance_filter = []
        for item in after_stock_type_filter:
            finance = [
                b for b in item.benefit_stocks
                if _is_finance_stock(b.get("name", ""), b.get("code", ""))
            ]
            for b in finance:
                finance_counts[(b.get("code", ""), b.get("name", ""))] += 1
            non_finance = [
                b for b in item.benefit_stocks
                if not _is_finance_stock(b.get("name", ""), b.get("code", ""))
            ]
            if not non_finance:
                removed_all_finance += 1
                finance_titles.append(item.title or "")
                continue
            item.benefit_stocks = non_finance
            after_finance_filter.append(item)
        if removed_all_finance > 0:
            logger.info(f"[Excel导出] 全金融类利好过滤掉 {removed_all_finance} 条")
    else:
        after_finance_filter = list(after_stock_type_filter)

    stats["removed_finance"] = removed_all_finance
    stats["finance_removed_companies"] = [
        {"code": code, "name": name, "count": count}
        for (code, name), count in finance_counts.most_common()
    ]
    stats["finance_removed_titles"] = finance_titles

    # 第四层过滤：大市值（可开关 / 阈值可调）
    after_large_cap_filter = []
    removed_large_cap_only = 0
    large_cap_counts = Counter()
    large_cap_titles = []
    if large_cap_threshold > 0:
        for item in after_finance_filter:
            large = [
                b for b in item.benefit_stocks
                if is_large_cap(b.get("code", ""), large_cap_threshold)
            ]
            for b in large:
                large_cap_counts[(b.get("code", ""), b.get("name", ""))] += 1
            small_mid_cap = [
                b for b in item.benefit_stocks
                if not is_large_cap(b.get("code", ""), large_cap_threshold)
            ]
            if not small_mid_cap:
                removed_large_cap_only += 1
                large_cap_titles.append(item.title or "")
                continue
            item.benefit_stocks = small_mid_cap
            after_large_cap_filter.append(item)
        if removed_large_cap_only > 0:
            logger.info(
                f"[Excel导出] 全大市值利好过滤掉 {removed_large_cap_only} 条"
                f"（>{large_cap_threshold:g}亿）"
            )
    else:
        after_large_cap_filter = list(after_finance_filter)

    stats["removed_large_cap"] = removed_large_cap_only
    stats["large_cap_threshold"] = large_cap_threshold
    stats["large_removed_companies"] = [
        {"code": code, "name": name, "count": count}
        for (code, name), count in large_cap_counts.most_common()
    ]
    stats["large_removed_titles"] = large_cap_titles

    def _company_brief(counter, limit=12):
        parts = [
            f"{name}({code})×{count}"
            for (code, name), count in counter.most_common(limit)
        ]
        if len(counter) > limit:
            parts.append(f"等{len(counter)}家")
        return "、".join(parts)

    if log_filtered_companies and finance_counts:
        logger.info(
            f"[过滤明细] 金融剔除 {len(finance_counts)} 家: "
            f"{_company_brief(finance_counts)}"
        )
        if finance_titles:
            logger.info(
                f"[过滤明细] 全金融整条删除 {len(finance_titles)} 条，例如: "
                f"{' / '.join(t[:40] for t in finance_titles[:3])}"
            )
    if log_filtered_companies and large_cap_counts:
        logger.info(
            f"[过滤明细] 大市值剔除 {len(large_cap_counts)} 家"
            f"(>{large_cap_threshold:g}亿): {_company_brief(large_cap_counts)}"
        )
        if large_cap_titles:
            logger.info(
                f"[过滤明细] 全大市值整条删除 {len(large_cap_titles)} 条，例如: "
                f"{' / '.join(t[:40] for t in large_cap_titles[:3])}"
            )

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
    stats["removed_low_star"] = removed_low_star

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
    stats["removed_duplicate_benefit"] = removed_dup_benefit

    filtered_items = dedup_items

    if not filtered_items:
        logger.warning("[Excel导出] 过滤后无数据，跳过生成")
        stats["final"] = 0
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

    include_w = any(getattr(x, "info_weight_band", "") for x in filtered_items)

    # 按重要性倒序 + 时间倒序排序
    sorted_items = sorted(
        filtered_items,
        key=lambda x: (-x.importance, -(x.info_weight or 0), -x.publish_time),
    )

    # 创建工作簿
    wb = Workbook()
    ws = wb.active
    ws.title = "财经资讯"

    # 表头
    headers = ["发布时间", "来源", "标题", "内容", "重要性"]
    if include_w:
        headers.append("信息权重")
    headers += ["利好", "URL"]

    # 边框样式（与 incomplete 报表一致）
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )

    # 表头样式
    header_font = Font(bold=True, color="FFFFFF", size=11, name="微软雅黑")
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = thin_border

    # 行高、列宽
    ws.row_dimensions[1].height = 25
    col_widths = {1: 18, 2: 14, 3: 50, 4: 80, 5: 8}
    if include_w:
        col_widths[6] = 12
        col_widths[7] = 65
        col_widths[8] = 50
    else:
        col_widths[6] = 65
        col_widths[7] = 50
    for col, width in col_widths.items():
        ws.column_dimensions[get_column_letter(col)].width = width

    # 写入数据
    for row_idx, item in enumerate(sorted_items, 2):
        time_str = ""
        if item.publish_time:
            time_str = datetime.fromtimestamp(item.publish_time, CST).strftime(
                "%Y-%m-%d %H:%M:%S"
            )

        benefit_text = _format_benefit(item.benefit_stocks)
        url = item.url or ""

        # 多平台验证标记：来源列加 [M]
        source_text = item.source_name or item.source
        if item.is_multi_source:
            source_text = f"{source_text}[M]"

        row_data = [
            time_str,
            source_text,
            item.title or "",
            item.content or "",
            _importance_label(item.importance),
        ]
        if include_w:
            band = getattr(item, "info_weight_band", "")
            score = getattr(item, "info_weight", 0) or 0
            row_data.append(f"{band} {float(score):.0f}" if band else "")
        row_data += [benefit_text, url]

        for col_idx, value in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.border = thin_border
            cell.alignment = Alignment(
                horizontal="left",
                vertical="top",
                wrap_text=True,
            )

        # 重要性列居中
        ws.cell(row=row_idx, column=5).alignment = Alignment(
            horizontal="center", vertical="center"
        )
        if include_w:
            ws.cell(row=row_idx, column=6).alignment = Alignment(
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

        # 原文链接超链接样式
        if url:
            link_cell = ws.cell(row=row_idx, column=8 if include_w else 7)
            link_cell.hyperlink = url
            link_cell.font = Font(color="0563C1", underline="single")

        # 重要性分级底色（与 incomplete 报表一致，只填充重要性单元格）
        fill_color = _importance_color(item.importance)
        ws.cell(row=row_idx, column=5).fill = PatternFill(
            start_color=fill_color, end_color=fill_color, fill_type="solid"
        )

    # 冻结首行
    ws.freeze_panes = "A2"

    # 自动筛选
    ws.auto_filter.ref = ws.dimensions

    # 保存（目标被 Excel 占用时自动改存）
    saved_path = _safe_save_workbook(
        wb, filepath, protect_shrink=protect_shrink
    )
    wb.close()
    stats["final"] = len(sorted_items)
    stats["output"] = saved_path
    logger.info(f"[Excel导出] 报表已生成: {saved_path}")
    logger.info(f"[Excel导出] 共 {len(sorted_items)} 条资讯")
    logger.info(
        f"[漏斗][Excel] 输入 {stats.get('input', 0)} → "
        f"板块 -{stats.get('removed_stock', 0)} → "
        f"无利好 -{stats.get('removed_no_benefit', 0)} → "
        f"未上市 -{stats.get('removed_unlisted', 0)} → "
        f"非主板 -{stats.get('removed_non_main', 0)} → "
        f"金融 -{stats.get('removed_finance', 0)} → "
        f"大市值 -{stats.get('removed_large_cap', 0)} → "
        f"星级 -{stats.get('removed_low_star', 0)} → "
        f"重复 -{stats.get('removed_duplicate_benefit', 0)} → "
        f"输出 {len(sorted_items)}"
    )

    return saved_path
