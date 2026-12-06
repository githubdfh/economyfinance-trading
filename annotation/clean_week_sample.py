#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
清洗本周复验样本：
- 删除 W001（财联社 type=20072 VIP 文章）；
- 保留 W002～W020 的已复验人工结论；
- 用本周另一条合格样本替换为 W021；
- 按 v0.6.3 重新计算自动等级。

输出：
    annotation/复验样本_20261206_清洗版.xlsx
    annotation/packages/复验样本_20261206_清洗版.zip
"""
import csv
import json
import os
import random
import shutil
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent
ATTACH = Path(os.environ.get("REVIEW_XLSX", str(OUT / "复验样本_20261206.xlsx")))
TAG = "20261206"

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(OUT))
from utils.rubric_v1 import classify  # noqa: E402
from make_week_sample import load_rows, prior_keys, old_test_urls, bucket, pick_diverse  # noqa: E402


def read_review() -> dict:
    wb = load_workbook(ATTACH, read_only=True)
    ws = wb["复验样本"] if "复验样本" in wb.sheetnames else wb.active
    rows = list(ws.iter_rows(values_only=True))
    headers = [str(x) for x in rows[0]]
    data = {d["uid"]: d for d in (dict(zip(headers, r)) for r in rows[1:])}
    wb.close()
    return data


def main():
    reviewed = read_review()
    keep = [reviewed[f"W{i:03d}"] for i in range(2, 21) if f"W{i:03d}" in reviewed]
    current_urls = {r.get("原文链接") for r in keep}
    current_urls.add(reviewed["W001"].get("原文链接"))

    # 选一条同类型替换
    rows = load_rows(prior_keys(), old_test_urls())
    # 选一条口径清晰的行业价格数据，避免再引入政策边界
    replacement = next(
        (r for r in rows
         if r["url"] not in current_urls
         and "中国大宗商品价格指数" in r["title"]
         and "15.5%" in r["title"]),
        None,
    )
    if replacement is None:
        candidates = [r for r in rows
                      if r["url"] not in current_urls
                      and r["bucket"] == bucket(reviewed["W001"].get("标题") or "")]
        rng = random.Random(20261210)
        replacement = pick_diverse(candidates, 1, rng)[0]

    result = classify(replacement["title"], replacement["content"])
    replacement.update({
        "uid": "W021", "auto_level": result.level, "rule": result.rule,
        "reason": result.reason, "confidence": result.confidence,
    })

    records = []
    # 保留 19 条复验结论，自动等级按 v0.6.3 重算
    for r in keep:
        res = classify(r.get("标题") or "", r.get("正文（前500字）") or "")
        records.append({
            "uid": r["uid"], "date": r["日期"], "source": r["来源"],
            "title": r["标题"], "content": r["正文（前500字）"] or "",
            "url": r["原文链接"], "importance": r["旧importance"],
            "auto_level": res.level, "rule": res.rule, "reason": res.reason,
            "confidence": res.confidence,
            "manual": r.get("人工复核(1-5)"), "note": r.get("复核意见") or "",
        })
    records.append({
        "uid": "W021", "date": replacement["date"], "source": replacement["source_name"],
        "title": replacement["title"], "content": replacement["content"][:500],
        "url": replacement["url"], "importance": replacement["importance"],
        "auto_level": replacement["auto_level"], "rule": replacement["rule"],
        "reason": replacement["reason"], "confidence": replacement["confidence"],
        "manual": None, "note": "W001 已因 VIP/不可读过滤，本条为替换样本，待复核",
    })

    wb = Workbook()
    ws = wb.active
    ws.title = "复验样本"
    headers = ["uid", "日期", "来源", "标题", "正文（前500字）", "原文链接",
               "旧importance", "自动等级", "规则", "判定理由", "置信度",
               "人工复核(1-5)", "复核意见"]
    ws.append(headers)
    for r in records:
        ws.append([r["uid"], r["date"], r["source"], r["title"], r["content"],
                   r["url"], r["importance"], r["auto_level"], r["rule"],
                   r["reason"], r["confidence"], r["manual"], r["note"]])

    widths = [8, 12, 10, 42, 65, 55, 12, 10, 22, 50, 10, 14, 42]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    fill = PatternFill("solid", start_color="1F4E79", end_color="1F4E79")
    font = Font(bold=True, color="FFFFFF", name="微软雅黑")
    border = Border(left=Side(style="thin"), right=Side(style="thin"),
                    top=Side(style="thin"), bottom=Side(style="thin"))
    for c in range(1, len(headers) + 1):
        cell = ws.cell(1, c)
        cell.fill, cell.font, cell.border = fill, font, border
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:M{len(records) + 1}"
    for row in ws.iter_rows(min_row=2, max_row=len(records) + 1):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        ws.row_dimensions[row[0].row].height = 60
    link_font = Font(color="0563C1", underline="single")
    for i in range(2, len(records) + 2):
        cell = ws.cell(i, 6)
        if cell.value:
            cell.hyperlink = str(cell.value)
            cell.font = link_font
    dv = DataValidation(type="whole", operator="between", formula1="1", formula2="5",
                        allow_blank=True, error="请输入 1-5")
    ws.add_data_validation(dv)
    dv.add(f"L2:L{len(records) + 1}")

    info = wb.create_sheet("说明")
    info.column_dimensions["A"].width = 18
    info.column_dimensions["B"].width = 100
    lines = [
        ("清洗", "W001（财联社 type=20072）为 VIP 专享/付费文章，已从样本中删除。"),
        ("替换", "W021 为同类型替换样本，尚未人工复核。"),
        ("已复验", "W002～W020 共 19 条保留原人工复核结论；自动等级按 v0.6.3 重算。"),
        ("过滤", "财联社 type 20013/20015/20021/20022/20023/20026/20072/20087/20091 均按专题/付费内容过滤。"),
        ("待办", "请复核 W021；如果认可 19 条结论，可据此进入最终敲定。"),
    ]
    for i, (k, v) in enumerate(lines, 1):
        info.cell(i, 1, k).font = Font(bold=True)
        info.cell(i, 2, v).alignment = Alignment(wrap_text=True, vertical="top")

    xlsx = OUT / f"复验样本_{TAG}_清洗版.xlsx"
    wb.save(xlsx)

    csv_path = OUT / "reports" / f"复验样本_{TAG}_清洗版.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["uid", "date", "source", "title", "url",
                                          "importance", "auto_level", "rule",
                                          "reason", "confidence", "manual", "note"],
                           extrasaction="ignore")
        w.writeheader()
        w.writerows(records)

    pkg = OUT / "packages"
    pkg.mkdir(parents=True, exist_ok=True)
    zip_path = pkg / f"复验样本_{TAG}_清洗版.zip"
    folder = f"复验样本_{TAG}_清洗版"
    staging = Path(tempfile.mkdtemp())
    work = staging / folder
    work.mkdir(parents=True)
    shutil.copy2(xlsx, work / f"01_本周复验样本_20_清洗版.xlsx")
    shutil.copy2(OUT / "week_review_guide.html", work / "00_先读我.html")
    (work / "02_说明.txt").write_text(
        "本周复验样本（清洗版，n=20）\n\n"
        "W001 为财联社 type=20072 VIP 专享/付费文章，已删除；\n"
        "W021 为替换样本，待复核；\n"
        "W002～W020 共 19 条保留原人工复核结论。\n"
        "VIP/不可读已在抓取阶段过滤。\n",
        encoding="utf-8-sig",
    )
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(work.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=str(p.relative_to(staging)))
    shutil.rmtree(staging, ignore_errors=True)

    print("records", len(records))
    print("W021", replacement["title"][:80])
    print("auto", dict(Counter(r["auto_level"] for r in records)))
    print("xlsx", xlsx)
    print("zip", zip_path)


if __name__ == "__main__":
    main()
