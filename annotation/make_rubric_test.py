#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
随机抽 20 条，按冻结的 v0.6.1 类型 5 档规则跑规则初判，
生成可人工查验的测试集。

用法：
    python annotation/make_rubric_test.py
输出：
    annotation/测试集_20261206.xlsx
    annotation/packages/测试集_20261206.zip
"""
import csv
import json
import random
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent
DB = ROOT / "data" / "news.db"
TAG = "20261206"
CST = timezone(timedelta(hours=8))

sys.path.insert(0, str(ROOT))
from utils.rubric_v1 import classify  # noqa: E402

sys.path.insert(0, str(OUT))
from build_calibration2 import classify as bucket_of, pick_diverse  # noqa: E402


def load_prior() -> set:
    keys = set()
    for name in ("metadata_20261206.csv", "calibration2_metadata_20261206.csv"):
        p = OUT / name
        if not p.exists():
            continue
        with p.open(encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                keys.add((r["source"], r["source_id"]))
    return keys


def load_rows(prior: set) -> list[dict]:
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    rows = []
    for r in db.execute(
        "SELECT source, source_id, source_name, title, content, publish_time, "
        "importance, url, content_hash FROM news ORDER BY source_id"
    ):
        if (r["source"], r["source_id"]) in prior:
            continue
        title = (r["title"] or "").strip()
        if not title:
            continue
        dt = datetime.fromtimestamp(float(r["publish_time"] or 0), CST)
        rows.append({
            "source": r["source"],
            "source_id": r["source_id"],
            "source_name": r["source_name"],
            "title": title,
            "content": (r["content"] or "").strip(),
            "publish_time": float(r["publish_time"] or 0),
            "date": dt.strftime("%Y-%m-%d"),
            "importance": int(r["importance"] or 2),
            "url": r["url"] or "",
            "content_hash": r["content_hash"] or "",
        })
    db.close()
    return rows


def main():
    rng = random.Random(20261208)
    prior = load_prior()
    rows = load_rows(prior)
    # 按类型分层随机：5 类各 4 条，保证测试集能覆盖 1～5 的边界
    by_bucket = {}
    for r in rows:
        by_bucket.setdefault(bucket_of(r["title"]), []).append(r)
    sample = []
    for bucket in ("national", "industry", "company", "low", "general"):
        sample.extend(pick_diverse(by_bucket.get(bucket, []), 4, rng))
    sample = sample[:20]
    rng.shuffle(sample)

    for i, r in enumerate(sample, 1):
        r["uid"] = f"T{i:03d}"
        result = classify(r["title"], r["content"])
        r["auto_level"] = result.level
        r["rule"] = result.rule
        r["reason"] = result.reason
        r["confidence"] = result.confidence

    # Excel
    wb = Workbook()
    ws = wb.active
    ws.title = "测试集"
    headers = ["uid", "日期", "来源", "标题", "正文（前500字）", "原文链接",
               "旧importance", "自动等级", "规则", "判定理由", "置信度",
               "人工复核(1-5)", "复核意见"]
    ws.append(headers)
    for r in sample:
        ws.append([
            r["uid"], r["date"], r["source_name"], r["title"],
            r["content"][:500], r["url"], r["importance"], r["auto_level"],
            r["rule"], r["reason"], r["confidence"], None, None,
        ])

    widths = [8, 12, 10, 40, 65, 55, 12, 10, 18, 50, 10, 14, 40]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    fill = PatternFill("solid", start_color="1F4E79", end_color="1F4E79")
    font = Font(bold=True, color="FFFFFF", name="微软雅黑")
    border = Border(left=Side(style="thin"), right=Side(style="thin"),
                    top=Side(style="thin"), bottom=Side(style="thin"))
    for c in range(1, len(headers) + 1):
        cell = ws.cell(1, c)
        cell.fill = fill
        cell.font = font
        cell.border = border
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:M{len(sample) + 1}"
    for row in ws.iter_rows(min_row=2, max_row=len(sample) + 1):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        ws.row_dimensions[row[0].row].height = 60
    link_font = Font(color="0563C1", underline="single")
    for i in range(2, len(sample) + 2):
        cell = ws.cell(i, 6)
        if cell.value:
            cell.hyperlink = str(cell.value)
            cell.font = link_font
    dv = DataValidation(type="whole", operator="between", formula1="1", formula2="5",
                        allow_blank=True, error="请输入 1-5")
    ws.add_data_validation(dv)
    dv.add(f"L2:L{len(sample) + 1}")

    info = wb.create_sheet("查验说明")
    info.column_dimensions["A"].width = 18
    info.column_dimensions["B"].width = 100
    lines = [
        ("用途", "随机抽 20 条，按冻结的 v0.6.1 类型 5 档规则做规则初判，供人工查验。"),
        ("重要", "自动等级是规则初判，不是最终答案；请重点看规则命中是否合理。"),
        ("怎么填", "对照标题/正文/链接，在“人工复核(1-5)”填你的判断，在“复核意见”写理由。"),
        ("样本", "已排除第一轮 280 条 + 第二轮 20 条校准样本，避免重复。"),
        ("规则", "5 国家政策 / 4 行业相关 / 3 单个公司公告 / 2 稍微有新内容 / 1 废话汇总外国假设；5>4>3>2>1。"),
    ]
    for i, (k, v) in enumerate(lines, 1):
        info.cell(i, 1, k).font = Font(bold=True)
        info.cell(i, 2, v).alignment = Alignment(wrap_text=True, vertical="top")

    xlsx_path = OUT / f"测试集_{TAG}.xlsx"
    wb.save(xlsx_path)

    # CSV
    csv_path = OUT / "reports" / f"测试集_{TAG}.csv"
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["uid", "date", "source", "title", "url",
                                          "importance", "auto_level", "rule",
                                          "reason", "confidence"],
                           extrasaction="ignore")
        w.writeheader()
        w.writerows(sample)

    md_path = OUT / "reports" / f"测试集_{TAG}.md"
    md = ["# Rubric 测试集（n=20）", "",
          f"- 规则：类型 5 档 v0.6.1（已冻结）",
          f"- 随机种子：20261208；已排除 {len(prior)} 条标注样本",
          f"- 自动初判分布：{dict(Counter(r['auto_level'] for r in sample))}",
          "",
          "| uid | 日期 | 来源 | 标题 | 自动 | 规则 |",
          "|---|---|---|---|---:|---|"]
    for r in sample:
        md.append(f"| {r['uid']} | {r['date']} | {r['source_name']} | {r['title'][:36]} | {r['auto_level']} | {r['rule']} |")
    md.append("")
    md.append("> 自动等级是规则初判，不是人工 gold；请在 Excel 的“人工复核”列填写判断。")
    md_path.write_text("\n".join(md), encoding="utf-8")

    # 分发包
    pkg_dir = OUT / "packages"
    pkg_dir.mkdir(parents=True, exist_ok=True)
    zip_path = pkg_dir / f"测试集_{TAG}.zip"
    folder = f"测试集_{TAG}"
    staging = Path(tempfile.mkdtemp())
    work = staging / folder
    work.mkdir(parents=True)
    shutil.copy2(xlsx_path, work / f"01_随机测试集_20.xlsx")
    (work / "00_先读我.html").write_text(
        """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>Rubric 测试集 n=20</title>
<style>body{margin:0;padding:30px;background:#f8fafc;color:#1f2937;
font-family:"Microsoft YaHei",Arial,sans-serif;line-height:1.75}main{max-width:960px;margin:auto;
background:#fff;border:1px solid #d1d5db;border-radius:10px;padding:36px 44px}
h1{font-size:28px;margin:0 0 6px}h2{font-size:20px;margin:26px 0 8px;border-bottom:2px solid #e5e7eb;padding-bottom:6px}
table{width:100%;border-collapse:collapse;font-size:14px;margin:10px 0}th,td{border:1px solid #d1d5db;padding:8px}
th{background:#f1f5f9}.callout{background:#eff6ff;border-left:4px solid #1d4ed8;padding:12px 16px;margin:14px 0}
.warn{background:#fff7ed;border-left:4px solid #ea580c;padding:12px 16px;margin:14px 0}
code{background:#f3f4f6;padding:1px 5px;border-radius:3px}</style></head><body><main>
<h1>Rubric 测试集（n=20）</h1>
<p>类型 5 档 Rubric v0.6.1（已冻结）｜2026-12-06</p>
<div class="callout"><strong>这是查验集，不是标注任务。</strong><br>
打开 <code>01_随机测试集_20.xlsx</code>，自动等级是规则初判；请在“人工复核”列写你的判断。</div>
<h2>规则</h2>
<table><tr><th>等级</th><th>标准</th></tr>
<tr><td>5 国家政策</td><td>中国国家级政策、国家级部委全国性行业政策、制度、监管、重大会议决定</td></tr>
<tr><td>4 行业相关</td><td>行业政策、规则、供需/价格变化、地方行业政策</td></tr>
<tr><td>3 单个公司公告</td><td>单公司公告、重大事件、监管处罚</td></tr>
<tr><td>2 稍微有新内容</td><td>有新增、可验证事实，但不属于 3/4/5</td></tr>
<tr><td>1 废话/汇总/外国大部分/假设</td><td>无新增事实、汇总、外国普通消息、预测/假设、纯行情、广告、传闻</td></tr>
</table>
<div class="warn">优先级 5&gt;4&gt;3&gt;2&gt;1。自动等级可能错，重点看“规则/判定理由”是否合理。</div>
<h2>怎么查验</h2>
<ol><li>逐条看标题、正文、原文链接；</li>
<li>在“人工复核(1-5)”填你的判断；</li>
<li>在“复核意见”写一句理由；</li>
<li>如果自动等级与你的判断不同，标出是规则错还是边界不清。</li></ol>
<p>样本已排除第一轮 280 条 + 第二轮 20 条校准样本。</p>
</main></body></html>""",
        encoding="utf-8",
    )
    (work / "02_测试说明.txt").write_text(
        "Rubric 测试集 n=20\n\n"
        "1. 打开 01_随机测试集_20.xlsx。\n"
        "2. 自动等级/规则/理由为规则初判，不是最终答案。\n"
        "3. 在“人工复核(1-5)”和“复核意见”填写你的判断。\n"
        "4. 重点看：规则是否命中、边界是否合理。\n"
        "5. 样本已排除第一轮 280 条 + 第二轮 20 条。\n",
        encoding="utf-8-sig",
    )
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(work.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=str(p.relative_to(staging)))
    shutil.rmtree(staging, ignore_errors=True)

    manifest = OUT / f"test_manifest_{TAG}.json"
    manifest.write_text(json.dumps({
        "seed": 20261208,
        "n": 20,
        "excluded": len(prior),
        "levels": dict(Counter(r["auto_level"] for r in sample)),
        "buckets": dict(Counter(bucket_of(r["title"]) for r in sample)),
        "sources": dict(Counter(r["source"] for r in sample)),
        "dates": len({r["date"] for r in sample}),
        "rubric": "type5-v1.0 / v0.6.1",
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print("样本:", len(sample))
    print("等级分布:", dict(Counter(r["auto_level"] for r in sample)))
    print("来源:", dict(Counter(r["source"] for r in sample)))
    print("日期数:", len({r["date"] for r in sample}))
    print("Excel:", xlsx_path)
    print("ZIP:", zip_path)


if __name__ == "__main__":
    main()
