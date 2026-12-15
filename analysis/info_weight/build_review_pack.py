"""生成 20 条信息权重人工复核包：全部 W2/W3（12条）+ 4条W1 + 4条W0（种子固定）。

产出：
- review_pack_20.xlsx：格式化、可填写的 Excel 复核表（主入口）
- review_pack_20.csv：机器可读的同一份表
- review_pack_20.md：逐条卡片式阅读版（不再用宽表）
"""
from __future__ import annotations

import csv
import json
import random
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "analysis" / "info_weight"


def _make_rows():
    pilot = {x["uid"]: x for x in json.loads(
        (BASE / "weight_pilot_60.json").read_text(encoding="utf-8"))["items"]}
    scores = json.loads(
        (BASE / "scores_pilot_v02_clean_independent.json").read_text(encoding="utf-8"))["scores"]
    hi = [u for u in scores if scores[u]["weight"]["band"] in ("W2", "W3")]
    w1 = sorted(u for u in scores if scores[u]["weight"]["band"] == "W1")
    w0 = sorted(u for u in scores if scores[u]["weight"]["band"] == "W0")
    rng = random.Random(20261215)
    chosen = hi + rng.sample(w1, 4) + rng.sample(w0, 4)

    rows = []
    for u in chosen:
        x, s = pilot[u], scores[u]
        rows.append({
            "uid": u, "v2_level": x["v2_level"], "w_band": s["weight"]["band"],
            "w_base": s["weight"]["base"],
            **{k.upper(): s[k] for k in "pmifdek"},
            "has_new_fact": s["has_new_fact"], "micro_anchor": s["micro_anchor"],
            "red_flag": s["red_flag"], "title": x["title"],
            "content": (x.get("content") or "").replace("\n", " "),
            "model_why": s["why"], "review_agree": "", "review_band": "", "review_note": "",
            "priority": "先看" if s["weight"]["band"] in ("W2", "W3") else "后看",
        })
    rows.sort(key=lambda r: -float(r["w_base"]))
    return rows


def _write_csv(rows):
    columns = ["uid", "priority", "v2_level", "w_band", "w_base",
               "P", "M", "I", "F", "D", "E", "K",
               "has_new_fact", "micro_anchor", "red_flag", "title", "content",
               "model_why", "review_agree", "review_band", "review_note"]
    path = BASE / "review_pack_20.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows([{k: r.get(k, "") for k in columns} for r in rows])
    return path


def _write_md(rows):
    lines = ["# 信息权重 v0.2 — 20 条复核包（阅读版）", "",
             "抽样：clean_independent 全部 W2/W3（12条）+ 随机4条W1 + 随机4条W0（seed 20261215）。",
             "先读「标题/正文」，自己判断 W 带，再看「模型判读」。填写请用同目录的 `review_pack_20.xlsx`。", ""]
    for i, r in enumerate(rows, 1):
        lines += [
            f"## {i}. {r['uid']} · 模型 **{r['w_band']}**（{r['w_base']:.1f}） · v2={r['v2_level']} · {r['priority']}",
            "",
            f"**标题**：{r['title']}",
            "",
            f"**正文**：{r['content']}",
            "",
            f"**模型判读**：{r['model_why']}",
            "",
            f"**评分**：P{r['P']} / M{r['M']} / I{r['I']} / F{r['F']} / D{r['D']} / E{r['E']} / K{r['K']}；"
            f"has_new_fact={r['has_new_fact']}，micro_anchor={r['micro_anchor']}，red_flag={r['red_flag']}",
            "",
        ]
    path = BASE / "review_pack_20.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _write_xlsx(rows):
    wb = Workbook()
    ws = wb.active
    ws.title = "复核表"

    title_font = Font(name="Microsoft YaHei", size=14, bold=True, color="FFFFFF")
    head_font = Font(name="Microsoft YaHei", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Microsoft YaHei", size=10)
    fill_head = PatternFill("solid", fgColor="1F4E3D")
    fill_title = PatternFill("solid", fgColor="173A2D")
    fill_input = PatternFill("solid", fgColor="FFF2CC")
    fill_high = PatternFill("solid", fgColor="FCE4D6")
    fill_low = PatternFill("solid", fgColor="F2F2F2")
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    wrap_top = Alignment(wrap_text=True, vertical="top")
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)

    headers = ["序号", "优先级", "UID", "v2 重要度", "标题", "关键内容",
               "模型 W 带", "模型基础分", "模型理由", "复核结论", "建议 W 带", "复核备注"]
    widths = [5, 8, 7, 8, 30, 58, 8, 9, 38, 12, 11, 30]
    for j, w in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(1, j).column_letter].width = w

    ws.merge_cells("A1:L1")
    ws["A1"] = "信息权重 v0.2 · 20 条复核表"
    ws["A1"].font = title_font
    ws["A1"].fill = fill_title
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:L2")
    ws["A2"] = ("先读 E–F（标题/内容），心里给档；再看 G–I（模型 W/分/理由）；只填 J–L。"
               "J 下拉：同意/边界/不同意；K 下拉：W0–W4/RED。右滑可看到全部列。")
    ws["A2"].font = Font(name="Microsoft YaHei", size=9, italic=True, color="555555")
    ws["A2"].alignment = Alignment(vertical="center", wrap_text=True, indent=1)
    ws.row_dimensions[2].height = 24

    for j, h in enumerate(headers, 1):
        c = ws.cell(3, j, h)
        c.font = head_font
        c.fill = fill_head
        c.alignment = center
        c.border = border
    ws.row_dimensions[3].height = 29

    for i, r in enumerate(rows, 4):
        vals = [i - 3, r["priority"], r["uid"], r["v2_level"], r["title"], r["content"],
                r["w_band"], r["w_base"], r["model_why"], "", "", ""]
        for j, v in enumerate(vals, 1):
            c = ws.cell(i, j, v)
            c.font = body_font
            c.border = border
            c.alignment = center if j in (1, 2, 3, 4, 7, 8, 10, 11) else wrap_top
            if j in (10, 11, 12):
                c.fill = fill_input
            elif j == 2:
                c.fill = fill_high if r["priority"] == "先看" else fill_low
        # 给长文本留足行高（估计每行约 24 个汉字）
        lines = max(len(r["content"]) / 25.0, len(r["title"]) / 18.0, len(r["model_why"]) / 20.0, 1)
        ws.row_dimensions[i].height = min(300, max(42, lines * 16 + 10))

    last = 3 + len(rows)
    ws.freeze_panes = "D4"
    ws.auto_filter.ref = f"A3:L{last}"

    dv_agree = DataValidation(type="list", formula1='"同意,边界,不同意"', allow_blank=True,
                              showErrorMessage=True, errorTitle="无效选项",
                              error="请选择：同意 / 边界 / 不同意",
                              promptTitle="复核结论", prompt="同意 / 边界 / 不同意")
    dv_band = DataValidation(type="list", formula1='"W0,W1,W2,W3,W4,RED"', allow_blank=True,
                             showErrorMessage=True, errorTitle="无效档位",
                             error="请选择 W0 / W1 / W2 / W3 / W4 / RED")
    ws.add_data_validation(dv_agree)
    ws.add_data_validation(dv_band)
    dv_agree.add(f"J4:J{last}")
    dv_band.add(f"K4:K{last}")

    # 复核结论条件格式：同意绿、边界黄、不同意红
    green = PatternFill("solid", fgColor="C6EFCE")
    yellow = PatternFill("solid", fgColor="FFEB9C")
    red = PatternFill("solid", fgColor="FFC7CE")
    ws.conditional_formatting.add(f"J4:J{last}", FormulaRule(formula=['$J4="同意"'], fill=green))
    ws.conditional_formatting.add(f"J4:J{last}", FormulaRule(formula=['$J4="边界"'], fill=yellow))
    ws.conditional_formatting.add(f"J4:J{last}", FormulaRule(formula=['$J4="不同意"'], fill=red))

    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    # 评分明细（方便看各维度）
    ws2 = wb.create_sheet("评分明细")
    h2 = ["UID", "v2", "W带", "基础分", "P", "M", "I", "F", "D", "E", "K",
          "新事实", "微观锚点", "RED", "标题", "模型理由"]
    w2 = [7, 5, 6, 8, 4, 4, 4, 4, 4, 4, 4, 8, 9, 6, 32, 52]
    for j, h in enumerate(h2, 1):
        c = ws2.cell(1, j, h)
        c.font = head_font
        c.fill = fill_head
        c.alignment = center
        c.border = border
        ws2.column_dimensions[c.column_letter].width = w2[j - 1]
    for i, r in enumerate(rows, 2):
        vals = [r["uid"], r["v2_level"], r["w_band"], r["w_base"], r["P"], r["M"], r["I"],
                r["F"], r["D"], r["E"], r["K"], r["has_new_fact"], r["micro_anchor"],
                r["red_flag"], r["title"], r["model_why"]]
        for j, v in enumerate(vals, 1):
            c = ws2.cell(i, j, v)
            c.font = body_font
            c.border = border
            c.alignment = center if j <= 14 else wrap_top
        ws2.row_dimensions[i].height = 30
    ws2.freeze_panes = "B2"
    ws2.auto_filter.ref = f"A1:P{1 + len(rows)}"

    # 说明
    ws3 = wb.create_sheet("说明")
    ws3.column_dimensions["A"].width = 110
    notes = [
        "信息权重 v0.2 · 20 条复核说明",
        "",
        "目标：检查 W 带是否合理；不是要求你同意模型的每个维度分。",
        "",
        "一、先独立判断（约 5 分钟）",
        "1. 看「复核表」E 标题、F 关键内容；先不看 G–I。",
        "2. 按下面档位想一下：这条会不会改变我对公司/行业 3–10 年的判断？",
        "   W3 模型级：可修订一个关键长期假设（行业规则/利润池/长期 ROIC 假设改变）",
        "   W2 认知级：只更新知识和跟踪清单，不改估值（宏观数据、尚无微观传导的政策）",
        "   W1 留意级：低权重线索（一般表态、单一来源、一次性价格）",
        "   W0：无新增可验证事实/纯行情/旧闻；RED：欺诈/杠杆危机/退市等先调查",
        "3. 再看 G–I（模型W、基础分、理由），在 J 选 同意/边界/不同意；",
        "   在 K 填你建议的档位；在 L 写一句理由（边界/不同意必填）。",
        "",
        "二、只做省力版也可以",
        "优先看「优先级=先看」的 12 条（全部 W2/W3）；后看的 8 条可留空。",
        "",
        "三、已经帮你隔离的污染",
        "这 20 条来自 clean_independent 评分（去除了文档示例泄漏；加了每条独立条款）。",
        "本表是 agent 初筛，你的判断作为独立人工层；不是共识就不对，分歧更值钱。",
        "",
        "四、你会拿回什么",
        "我会统计：完全同意率、±1档内率、边界/不同意清单；并把分歧归纳为阈值/权重/prompt 问题。",
    ]
    for i, text in enumerate(notes, 1):
        c = ws3.cell(i, 1, text)
        c.font = Font(name="Microsoft YaHei", size=14 if i == 1 else 10,
                      bold=(i == 1 or text.startswith(("一、", "二、", "三、", "四、"))))
        c.alignment = Alignment(wrap_text=True, vertical="top")
    ws3.column_dimensions["A"].width = 120

    path = BASE / "review_pack_20.xlsx"
    wb.save(path)
    return path


def main():
    rows = _make_rows()
    csv_path = _write_csv(rows)
    md_path = _write_md(rows)
    xlsx_path = _write_xlsx(rows)
    print(f"wrote {xlsx_path}, {csv_path}, {md_path} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
