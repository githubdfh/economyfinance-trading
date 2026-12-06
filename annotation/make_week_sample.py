#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从本周（2026-11-30 ~ 2026-12-06）最新数据中抽 20 条复验样本。

- 排除此前 300 条标注样本和旧测试集 URL；
- 先过滤 VIP/不可读内容；
- 按类型分层随机（5 类各 4 条），覆盖 1～5；
- 用 v0.6.2 的 rubric_v1 生成自动初判，人工复核列留空。

输出：
    annotation/复验样本_20261206.xlsx
    annotation/packages/复验样本_20261206.zip
"""
import csv
import io
import json
import os
import random
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent
DB = ROOT / "data" / "news.db"
BACKUP = Path(os.environ.get("ANNOTATION_BACKUP", str(OUT / "annotation_backup.zip")))
TAG = "20261206"
CST = timezone(timedelta(hours=8))
WEEK_START = "2026-11-30"
WEEK_END = "2026-12-06"

sys.path.insert(0, str(ROOT))
from models import NewsItem  # noqa: E402
from utils.content_filter import is_unreadable  # noqa: E402
from utils.rubric_v1 import classify  # noqa: E402


def prior_keys() -> set:
    keys = set()
    if not BACKUP.exists():
        return keys
    with zipfile.ZipFile(BACKUP) as zf:
        for name in ("metadata_20261206.csv", "calibration2_metadata_20261206.csv"):
            try:
                with zf.open(name) as f:
                    for r in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
                        keys.add((r["source"], r["source_id"]))
            except KeyError:
                pass
    return keys


def old_test_urls() -> set:
    p = OUT / "reports" / f"测试集_{TAG}.csv"
    urls = set()
    if p.exists():
        with p.open(encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if r.get("url"):
                    urls.add(r["url"])
    return urls


def bucket(title: str) -> str:
    if any(k in title for k in ["国务院", "央行", "证监会", "财政部", "发改委",
                                 "工信部", "商务部", "能源局", "降准", "降息", "加息"]):
        return "national"
    if any(k in title for k in ["行业", "产业", "补贴", "准入", "产能", "价格",
                                 "供需", "规划", "协会", "论坛", "展会"]):
        return "industry"
    if any(k in title for k in ["公告", "回购", "派息", "分红", "合同", "中标",
                                 "业绩", "减持", "增持", "立案", "问询", "收购",
                                 "并购", "重组", "股东", "子公司", "新设", "设立"]):
        return "company"
    if any(k in title for k in ["汇总", "盘点", "回顾", "收盘", "行情", "早报",
                                 "晚报", "预测", "预计", "研报", "观点", "评论",
                                 "图示", "一览"]):
        return "low"
    return "general"


def pick_diverse(rows: list[dict], k: int, rng: random.Random) -> list[dict]:
    by_date = defaultdict(list)
    for r in rows:
        by_date[r["date"]].append(r)
    for b in by_date.values():
        rng.shuffle(b)
    dates = list(by_date)
    rng.shuffle(dates)

    out, used_sources = [], set()
    while len(out) < k:
        moved = False
        for d in dates:
            if not by_date[d]:
                continue
            cand = by_date[d]
            idx = next((i for i, r in enumerate(cand) if r["source"] not in used_sources), None)
            if idx is None:
                idx = rng.randrange(len(cand))
            r = cand.pop(idx)
            out.append(r)
            used_sources.add(r["source"])
            moved = True
            if len(out) >= k:
                break
        if not moved:
            break
    return out


def load_rows(prior: set, test_urls: set) -> list[dict]:
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    rows = []
    for r in db.execute(
        "SELECT source, source_id, source_name, title, content, publish_time, "
        "importance, url, content_hash, raw_data FROM news "
        "WHERE date(publish_time,'unixepoch','+8 hours') BETWEEN ? AND ? "
        "ORDER BY source, publish_time, source_id",
        (WEEK_START, WEEK_END),
    ):
        if (r["source"], r["source_id"]) in prior:
            continue
        if r["url"] in test_urls:
            continue
        title = (r["title"] or "").strip()
        content = (r["content"] or "").strip()
        if not title and not content:
            continue
        try:
            raw_data = json.loads(r["raw_data"] or "{}")
        except (TypeError, ValueError):
            raw_data = {}
        item = NewsItem(
            id=r["source_id"], source=r["source"], source_name=r["source_name"],
            title=title, content=content, url=r["url"] or "",
            publish_time=float(r["publish_time"] or 0),
            raw_data=raw_data,
        )
        skip, _ = is_unreadable(item)
        if skip:
            continue
        dt = datetime.fromtimestamp(float(r["publish_time"] or 0), CST)
        rows.append({
            "source": r["source"], "source_id": r["source_id"],
            "source_name": r["source_name"], "title": title, "content": content,
            "publish_time": float(r["publish_time"] or 0),
            "date": dt.strftime("%Y-%m-%d"),
            "importance": int(r["importance"] or 2),
            "url": r["url"] or "", "content_hash": r["content_hash"] or "",
            "bucket": bucket(title),
        })
    db.close()
    return rows


def main():
    rng = random.Random(20261209)
    rows = load_rows(prior_keys(), old_test_urls())
    by_bucket = defaultdict(list)
    for r in rows:
        by_bucket[r["bucket"]].append(r)

    selected = []
    for b in ("national", "industry", "company", "low", "general"):
        selected.extend(pick_diverse(by_bucket[b], 4, rng))
    # 去重/补齐
    seen, unique = set(), []
    for r in selected:
        key = (r["source"], r["source_id"])
        if key not in seen:
            seen.add(key)
            unique.append(r)
    selected = unique[:20]
    if len(selected) < 20:
        raise SystemExit(f"样本不足: {len(selected)}")

    rng.shuffle(selected)
    for i, r in enumerate(selected, 1):
        r["uid"] = f"W{i:03d}"
        result = classify(r["title"], r["content"])
        r["auto_level"] = result.level
        r["rule"] = result.rule
        r["reason"] = result.reason
        r["confidence"] = result.confidence

    wb = Workbook()
    ws = wb.active
    ws.title = "复验样本"
    headers = ["uid", "日期", "来源", "标题", "正文（前500字）", "原文链接",
               "旧importance", "自动等级", "规则", "判定理由", "置信度",
               "人工复核(1-5)", "复核意见"]
    ws.append(headers)
    for r in selected:
        ws.append([r["uid"], r["date"], r["source_name"], r["title"],
                   r["content"][:500], r["url"], r["importance"], r["auto_level"],
                   r["rule"], r["reason"], r["confidence"], None, None])

    widths = [8, 12, 10, 42, 65, 55, 12, 10, 20, 50, 10, 14, 40]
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
    ws.auto_filter.ref = f"A1:M{len(selected) + 1}"
    for row in ws.iter_rows(min_row=2, max_row=len(selected) + 1):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        ws.row_dimensions[row[0].row].height = 60
    link_font = Font(color="0563C1", underline="single")
    for i in range(2, len(selected) + 2):
        cell = ws.cell(i, 6)
        if cell.value:
            cell.hyperlink = str(cell.value)
            cell.font = link_font
    dv = DataValidation(type="whole", operator="between", formula1="1", formula2="5",
                        allow_blank=True, error="请输入 1-5")
    ws.add_data_validation(dv)
    dv.add(f"L2:L{len(selected) + 1}")

    info = wb.create_sheet("查验说明")
    info.column_dimensions["A"].width = 18
    info.column_dimensions["B"].width = 100
    lines = [
        ("样本", "2026-11-30～2026-12-06 本周最新资讯，随机抽 20 条，按类型分层。"),
        ("已排除", "此前 300 条标注样本 + 旧测试集 URL；VIP/不可读已在抓取阶段过滤。"),
        ("怎么查", "看标题/正文/链接，在“人工复核(1-5)”填你的判断，在“复核意见”写理由。"),
        ("自动等级", "rubric_v1 规则初判，不是人工 gold；重点看规则/理由是否合理。"),
    ]
    for i, (k, v) in enumerate(lines, 1):
        info.cell(i, 1, k).font = Font(bold=True)
        info.cell(i, 2, v).alignment = Alignment(wrap_text=True, vertical="top")

    xlsx = OUT / f"复验样本_{TAG}.xlsx"
    wb.save(xlsx)

    csv_path = OUT / "reports" / f"复验样本_{TAG}.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["uid", "date", "source", "title", "url",
                                          "importance", "auto_level", "rule",
                                          "reason", "confidence"],
                           extrasaction="ignore")
        w.writeheader()
        w.writerows(selected)

    md_path = OUT / "reports" / f"复验样本_{TAG}.md"
    md = ["# 本周复验样本（n=20）", "",
          f"- 范围：{WEEK_START}～{WEEK_END}",
          "- 已排除此前 300 条标注样本 + 旧测试集 URL，并过滤 VIP/不可读",
          f"- 自动初判分布：{dict(Counter(r['auto_level'] for r in selected))}",
          "",
          "| uid | 日期 | 来源 | 标题 | 自动 | 规则 |",
          "|---|---|---|---|---:|---|"]
    for r in selected:
        md.append(f"| {r['uid']} | {r['date']} | {r['source_name']} | {r['title'][:36]} | {r['auto_level']} | {r['rule']} |")
    md.append("")
    md_path.write_text("\n".join(md), encoding="utf-8")

    # 分发包
    pkg = OUT / "packages"
    pkg.mkdir(parents=True, exist_ok=True)
    zip_path = pkg / f"复验样本_{TAG}.zip"
    folder = f"复验样本_{TAG}"
    staging = Path(tempfile.mkdtemp())
    work = staging / folder
    work.mkdir(parents=True)
    shutil.copy2(xlsx, work / f"01_本周复验样本_20.xlsx")
    shutil.copy2(OUT / "week_review_guide.html", work / "00_先读我.html")
    (work / "02_说明.txt").write_text(
        "本周复验样本（n=20）\n\n"
        f"范围：{WEEK_START}～{WEEK_END}\n"
        "1. 打开 01_本周复验样本_20.xlsx。\n"
        "2. 自动等级是 rubric_v1 规则初判，不是 gold。\n"
        "3. 在“人工复核(1-5)”和“复核意见”填写你的判断。\n"
        "4. 已排除此前 300 条标注样本 + 旧测试集；VIP/不可读已在抓取阶段过滤。\n",
        encoding="utf-8-sig",
    )
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(work.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=str(p.relative_to(staging)))
    shutil.rmtree(staging, ignore_errors=True)

    manifest = OUT / f"week_sample_manifest_{TAG}.json"
    manifest.write_text(json.dumps({
        "seed": 20261209, "n": 20, "range": [WEEK_START, WEEK_END],
        "excluded_prior": 300,
        "levels": dict(Counter(r["auto_level"] for r in selected)),
        "buckets": dict(Counter(r["bucket"] for r in selected)),
        "sources": dict(Counter(r["source"] for r in selected)),
        "dates": len({r["date"] for r in selected}),
        "rubric": "type5-v1.1 / v0.6.2",
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print("样本:", len(selected))
    print("等级:", dict(Counter(r["auto_level"] for r in selected)))
    print("类型:", dict(Counter(r["bucket"] for r in selected)))
    print("日期数:", len({r["date"] for r in selected}))
    print("Excel:", xlsx)
    print("ZIP:", zip_path)


if __name__ == "__main__":
    main()
