"""
JSONL 转 Excel 工具模块

将 output/news 目录下的 JSONL 文件转换为排版得当的 Excel 文件，
保存到 output/complete 目录（或调用方指定目录）。
"""
import json
import os
import glob
import re
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from loguru import logger

# 兼容直接运行 `python utils/jsonl_to_excel.py`：
# 此时 sys.path[0] 是 utils/，需要把项目根目录补进来才能 import utils.*
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils.importance import color as importance_color
from utils.importance import label as importance_label
from utils.importance_rubric import is_red_record


_PARSE_CACHE: Dict[tuple, List[dict]] = {}


def parse_jsonl_file(file_path: str) -> List[dict]:
    """解析 JSONL 文件，返回新闻列表。

    按 (路径, 大小, mtime) 缓存：一次导出会为 incomplete / significant
    两个目标各解析同样的 4 个日文件，缓存后只解析一遍。
    """
    try:
        st = os.stat(file_path)
        key = (file_path, st.st_size, st.st_mtime_ns)
    except OSError:
        key = None
    if key is not None and key in _PARSE_CACHE:
        return _PARSE_CACHE[key]

    news_list = []
    with open(file_path, 'r', encoding='utf-8') as f:
        # 按 \n 读取（file 迭代本身只按 \n），避免 splitlines 误拆 U+2028
        for line in f.read().split("\n"):
            line = line.strip()
            if line:
                try:
                    data = json.loads(line)
                    news_list.append(data)
                except json.JSONDecodeError as e:
                    logger.warning(f"JSONL 解析错误：{file_path} - {e}")
    if key is not None:
        if len(_PARSE_CACHE) > 16:
            _PARSE_CACHE.clear()
        _PARSE_CACHE[key] = news_list
    return news_list


def format_importance(importance: int) -> str:
    """格式化重要性标签（1 普通 / 2 一般 / 3 重要 / 4 重大 / 5 超级）"""
    return importance_label(importance)


def _safe_save_workbook(wb, output_path: str) -> str:
    """原子保存；目标被 Excel 占用时自动改用带时间戳的文件名。"""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    wb.save(tmp)

    for attempt in range(8):
        try:
            os.replace(tmp, path)
            return str(path)
        except PermissionError:
            if attempt == 7:
                alt = path.with_name(
                    f"{path.stem}_locked_{datetime.now().strftime('%H%M%S')}.xlsx"
                )
                os.replace(tmp, alt)
                logger.warning(
                    f"[JSONL转换] 目标文件被占用，已改存: {alt}"
                )
                return str(alt)
            time.sleep(0.25 * (attempt + 1))
    return str(path)


def create_excel_from_news(news_list: List[dict], output_path: str,
                           include_importance: bool = True) -> int:
    """
    从新闻列表创建 Excel 文件，返回记录数。

    include_importance=False 时不输出"重要性"列；默认输出。
    """
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    except ImportError:
        raise ImportError("需要安装 openpyxl: pip install openpyxl")

    wb = Workbook()
    ws = wb.active
    ws.title = "财经资讯"

    # 定义样式
    header_font = Font(bold=True, color="FFFFFF", name='微软雅黑')
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    cell_border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    normal_alignment = Alignment(wrap_text=True, vertical='top')

    # 列定义：(表头, 列宽)
    columns = [
        ("发布时间", 18),
        ("来源", 12),
        ("标题", 35),
        ("内容", 60),
    ]
    if include_importance:
        columns.append(("重要性", 10))
    include_info_weight = any(str(n.get("info_weight_band") or "") for n in news_list)
    if include_info_weight:
        columns.append(("信息权重", 12))
    columns.append(("URL", 50))

    # 写入表头 + 列宽
    for col_idx, (header_name, width) in enumerate(columns, 1):
        cell = ws.cell(row=1, column=col_idx, value=header_name)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = cell_border
        ws.column_dimensions[cell.column_letter].width = width

    # 写入数据
    row_idx = 2
    for news in news_list:
        # 转换时间戳为可读格式
        publish_time = news.get('publish_time_str', '')
        if not publish_time and 'publish_time' in news:
            try:
                ts = news['publish_time']
                publish_time = datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M:%S')
            except Exception:
                publish_time = ''

        # 提取数据
        source_name = news.get('source_name', news.get('source', ''))
        if news.get('is_multi_source'):
            source_name = f"{source_name}[M]"

        values = {
            "发布时间": publish_time,
            "来源": source_name,
            "标题": news.get('title', ''),
            "内容": news.get('content', ''),
            "URL": news.get('url', ''),
        }
        if include_importance:
            values["重要性"] = format_importance(news.get('importance', 2))
        if include_info_weight:
            band = str(news.get('info_weight_band') or "")
            score = news.get('info_weight') or 0
            values["信息权重"] = f"{band} {float(score):.0f}" if band else ""

        for col_idx, (header_name, _) in enumerate(columns, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=values.get(header_name, ''))
            cell.alignment = normal_alignment
            cell.border = cell_border

            if header_name == "重要性":
                importance = news.get('importance', 2)
                fill_color = importance_color(importance)
                cell.fill = PatternFill(
                    start_color=fill_color,
                    end_color=fill_color,
                    fill_type="solid",
                )
            elif header_name == "URL" and values["URL"]:
                # 让 read 目录的原文链接也可直接点击
                cell.hyperlink = str(values["URL"])
                cell.font = Font(color="0563C1", underline="single")

        row_idx += 1

    # 冻结首行
    ws.freeze_panes = 'A2'

    # 保存文件（目标被 Excel 占用时自动改存）
    _safe_save_workbook(wb, output_path)
    return len(news_list)


def _extract_date(filename: str) -> str:
    """从 news_YYYYMMDD.jsonl 提取日期串，提取不到返回空串"""
    match = re.search(r"(\d{8})", os.path.basename(filename))
    return match.group(1) if match else ""


def get_latest_jsonl_file(input_dir: str, files: Optional[Iterable[str]] = None) -> Optional[str]:
    """获取最新生成的 JSONL 文件路径（可按候选文件列表限定）"""
    jsonl_files = list(files) if files is not None else glob.glob(os.path.join(input_dir, "*.jsonl"))
    
    if not jsonl_files:
        return None
    
    # 方案 1：优先根据文件名中的日期排序 (news_YYYYMMDD.jsonl)
    # 尝试按文件名日期排序
    files_with_date = [(f, _extract_date(f)) for f in jsonl_files]
    files_with_date = [(f, d) for f, d in files_with_date if d]
    
    if files_with_date:
        # 按文件名中的日期降序排列
        latest = max(files_with_date, key=lambda x: x[1])[0]
        return latest
    
    # 方案 2：如果文件名没有日期，按修改时间排序
    latest = max(jsonl_files, key=os.path.getmtime)
    return latest


def convert_jsonl_files(input_dir: str, output_dir: str, only_latest: bool = True,
                        include_importance: bool = True,
                        min_importance: int = 1,
                        dates: Optional[Iterable[str]] = None,
                        start_ts: Optional[float] = None,
                        end_ts: Optional[float] = None,
                        filename_suffix: str = "") -> Dict:
    """
    转换 JSONL 文件为 Excel
    
    Args:
        input_dir: JSONL 文件所在目录
        output_dir: Excel 输出目录
        only_latest: 是否只转换最新的 JSONL 文件（默认 True）
        include_importance: 是否输出"重要性"列
        min_importance: 只保留 >= 该等级的记录（significant 版本传 3）
        dates: 只转换文件名日期命中的那些天（YYYYMMDD 字符串集合）；
               批量模式传窗口覆盖的日期，避免把整个归档目录重转一遍。
        start_ts/end_ts: 只保留发布时间落在窗口内的记录；None 表示不过滤。
        
    Returns:
        包含 total_files 和 total_records 的字典
    """
    # 确保输出目录存在
    os.makedirs(output_dir, exist_ok=True)

    # 查找所有 JSONL 文件
    all_jsonl_files = sorted(glob.glob(os.path.join(input_dir, "*.jsonl")))
    
    if not all_jsonl_files:
        return {"total_files": 0, "total_records": 0}

    # 按窗口日期过滤文件：只转换窗口覆盖的那几天，历史归档不动
    if dates:
        wanted = {str(d) for d in dates}
        filtered = [f for f in all_jsonl_files if _extract_date(f) in wanted]
        logger.info(
            f"[JSONL转换] 窗口日期 {sorted(wanted)}，命中 {len(filtered)}/{len(all_jsonl_files)} 个文件"
        )
        all_jsonl_files = filtered
        if not all_jsonl_files:
            return {"total_files": 0, "total_records": 0, "details": []}

    # 如果只转换最新文件，则找到最新的
    if only_latest:
        latest_file = get_latest_jsonl_file(input_dir, all_jsonl_files)
        if latest_file and latest_file in all_jsonl_files:
            jsonl_files = [latest_file]
        else:
            # 找不到最新文件，不转换
            return {"total_files": 0, "total_records": 0}
    else:
        jsonl_files = all_jsonl_files

    if not jsonl_files:
        return {"total_files": 0, "total_records": 0}

    total_records = 0
    details = []

    for jsonl_file in jsonl_files:
        filename = os.path.basename(jsonl_file)
        base_name = os.path.splitext(filename)[0]
        excel_filename = f"{base_name}{filename_suffix}.xlsx"
        output_path = os.path.join(output_dir, excel_filename)

        # 解析 JSONL
        news_list = parse_jsonl_file(jsonl_file)

        # 只保留窗口内记录（文件按天归档，窗口起点可能落在某天中间）
        if start_ts is not None and end_ts is not None:
            news_list = [
                n for n in news_list
                if start_ts <= float(n.get("publish_time") or 0) <= end_ts
            ]

        # 重要性门槛：低于门槛的记录不写入 read Excel
        if min_importance and int(min_importance) > 1:
            news_list = [
                n for n in news_list
                if is_red_record(n)
                or int(n.get("importance") or 2) >= int(min_importance)
            ]

        if not news_list:
            if os.path.exists(output_path):
                stale = f"{output_path}.stale"
                try:
                    os.replace(output_path, stale)
                    logger.warning(
                        f"[JSONL转换] {filename} 过滤后为空，旧报表已标记为 {stale}"
                    )
                except OSError as e:
                    logger.error(f"[JSONL转换] 旧报表标记失败 {output_path}: {e}")
            else:
                logger.info(f"[JSONL转换] {filename} 过滤后为空，跳过")
            continue

        # 创建 Excel（单个文件失败不阻塞其它日期）
        try:
            record_count = create_excel_from_news(
                news_list, output_path, include_importance=include_importance
            )
        except Exception as e:
            logger.error(f"[JSONL转换] {filename} 转换失败: {e}")
            continue
        total_records += record_count
        details.append({"file": filename, "records": record_count})

    return {
        "total_files": len(details),
        "total_records": total_records,
        "details": details,
    }


def main():
    """独立运行时的入口函数"""
    import argparse

    parser = argparse.ArgumentParser(description="JSONL 转 Excel 工具")
    parser.add_argument("--input", default="output/news", help="JSONL 输入目录")
    parser.add_argument("--output", default="output/incomplete", help="Excel 输出目录")
    parser.add_argument("--all", action="store_true", 
                        help="转换所有 JSONL 文件（默认只转换最新的）")
    parser.add_argument("--no-importance", action="store_true",
                        help="不输出\"重要性\"列（仅抓取版）")
    parser.add_argument("--min-importance", type=int, default=1,
                        help="只输出 >= 该星级的记录（默认 1=不过滤）")
    parser.add_argument("--suffix", default="_incomplete",
                        help="输出文件名后缀，例如 _incomplete")
    args = parser.parse_args()

    print(f"正在转换 {args.input} 中的 JSONL 文件...")

    result = convert_jsonl_files(
        args.input, args.output,
        only_latest=not args.all,
        include_importance=not args.no_importance,
        min_importance=args.min_importance,
        filename_suffix=args.suffix,
    )

    if result["total_files"] > 0:
        print(f"完成！共 {result['total_files']} 个文件，{result['total_records']} 条记录")
        print(f"输出目录: {args.output}")
    else:
        print("未找到任何 JSONL 文件")


if __name__ == "__main__":
    main()
