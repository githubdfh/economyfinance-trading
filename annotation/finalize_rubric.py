#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rubric 定稿：校验 20/20，生成定稿版 Excel / 说明 / 压缩包。"""
import csv
import json
import shutil
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

ROOT = Path(__file__).resolve().parent.parent
ANN = Path(__file__).resolve().parent
SRC = ANN / "复验样本_20261206_清洗版.xlsx"
TAG = "20261206"
OUT = ANN / f"复验样本_{TAG}_定稿版.xlsx"
REPORT = ANN / "reports" / f"敲定报告_{TAG}.md"


def main():
    wb = load_workbook(SRC)
    ws = wb["复验样本"]
    rows = []
    for r in range(2, ws.max_row + 1):
        rows.append({
            "uid": ws.cell(r, 1).value,
            "auto": int(ws.cell(r, 8).value),
            "manual": int(ws.cell(r, 12).value),
            "rule": ws.cell(r, 9).value,
        })
    if len(rows) != 20:
        raise SystemExit(f"样本不是 20 条: {len(rows)}")
    diffs = [x for x in rows if x["auto"] != x["manual"]]
    if diffs:
        raise SystemExit(f"仍有差异: {diffs}")

    # 定稿版 Excel：加一行状态说明，不动数据
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:M{len(rows) + 1}"
    info = wb["说明"] if "说明" in wb.sheetnames else wb.create_sheet("说明")
    info.cell(1, 1, "状态").font = Font(bold=True)
    info.cell(1, 2, "Rubric v1.0 定稿，20/20 自动与人工一致；标注程序关闭。")
    info.cell(2, 1, "日期").font = Font(bold=True)
    info.cell(2, 2, "2026-12-06")
    wb.save(OUT)
    wb.close()

    metrics = {
        "n": len(rows),
        "exact": len(rows) - len(diffs),
        "exact_rate": 1.0,
        "auto_dist": dict(sorted(Counter(x["auto"] for x in rows).items())),
        "manual_dist": dict(sorted(Counter(x["manual"] for x in rows).items())),
        "rubric": "v1.0",
        "status": "final",
    }
    (ANN / "reports" / f"敲定数据_{TAG}.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    # 定稿说明
    guide = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>Rubric v1.0 定稿说明</title>
<style>body{margin:0;padding:30px;background:#f8fafc;color:#1f2937;font-family:"Microsoft YaHei",Arial,sans-serif;line-height:1.75}
main{max-width:960px;margin:auto;background:#fff;border:1px solid #d1d5db;border-radius:10px;padding:36px 44px}
h1{font-size:28px;margin:0 0 6px}h2{font-size:20px;margin:26px 0 8px;border-bottom:2px solid #e5e7eb;padding-bottom:6px}
table{width:100%;border-collapse:collapse;font-size:14px;margin:10px 0}th,td{border:1px solid #d1d5db;padding:8px}
th{background:#f1f5f9}.ok{background:#f0fdf4;border-left:4px solid #16a34a;padding:12px 16px;margin:14px 0}
.warn{background:#fff7ed;border-left:4px solid #ea580c;padding:12px 16px;margin:14px 0}
code{background:#f3f4f6;padding:1px 5px;border-radius:3px}</style></head><body><main>
<h1>重要性 Rubric v1.0 定稿</h1>
<p>2026-12-06 ｜ 本周复验清洗版 n=20</p>
<div class="ok"><strong>20/20 自动与人工一致。</strong><br>Rubric 定稿，标注程序关闭。</div>
<h2>最终五档</h2>
<table><tr><th>等级</th><th>标准</th></tr>
<tr><td>5 国家政策</td><td>中国国家级政策、国家级部委全国性行业政策、制度、监管、重大会议决定</td></tr>
<tr><td>4 行业相关</td><td>行业政策/规则/供需/价格变化、地方行业政策；龙头明确改变行业</td></tr>
<tr><td>3 单个公司公告</td><td>单公司公告、重大事件、监管处罚；非龙头行业事件</td></tr>
<tr><td>2 稍微有新内容</td><td>有新增、可验证事实，但不属于 3/4/5</td></tr>
<tr><td>1 废话/汇总/外国大部分/假设</td><td>无新增事实、汇总、外国普通消息、预测/假设、纯行情、广告、传闻</td></tr>
</table>
<p><strong>优先级：5 &gt; 4 &gt; 3 &gt; 2 &gt; 1，重叠取最高。</strong></p>
<h2>定稿要点</h2>
<ul>
<li>W001 VIP 专享/付费文章已过滤；财联社特殊 type 统一拦截；</li>
<li>W011 大型主权基金/养老金资金流 → 4；</li>
<li>W016 局部/小型冲突无主权表态 → 2；</li>
<li>W018 行业龙头价格变化 → 4；</li>
<li>W021 替换样本人工复核 4，20 条全部一致。</li>
</ul>
<div class="warn">后续只修 <code>rubric_v1</code> 实现，不再改 Rubric 文本；标注程序不再重启。</div>
</main></body></html>"""
    html = ANN / "final_guide.html"
    html.write_text(guide, encoding="utf-8")

    # 压缩包
    pkg = ANN / "packages"
    pkg.mkdir(parents=True, exist_ok=True)
    zip_path = pkg / f"复验样本_{TAG}_定稿版.zip"
    folder = f"复验样本_{TAG}_定稿版"
    staging = Path(tempfile.mkdtemp())
    work = staging / folder
    work.mkdir(parents=True)
    shutil.copy2(OUT, work / f"01_复验样本_20_定稿.xlsx")
    shutil.copy2(html, work / "00_定稿说明.html")
    shutil.copy2(REPORT, work / "02_敲定报告.md")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(work.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=str(p.relative_to(staging)))
    shutil.rmtree(staging, ignore_errors=True)

    print("20/20 OK")
    print("xlsx:", OUT)
    print("zip:", zip_path)
    print("metrics:", metrics)


if __name__ == "__main__":
    main()
