"""生成 unseen holdout 20 条的盲评工作簿（先自己给 W，再看 v0.2/v0.4 对照）。"""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "analysis" / "info_weight"

TITLE_FONT = Font(name="Microsoft YaHei", size=14, bold=True, color="FFFFFF")
HEAD_FONT = Font(name="Microsoft YaHei", size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Microsoft YaHei", size=10)
FILL_TITLE = PatternFill("solid", fgColor="173A2D")
FILL_HEAD = PatternFill("solid", fgColor="1F4E3D")
FILL_INPUT = PatternFill("solid", fgColor="FFF2CC")
FILL_DIFF = PatternFill("solid", fgColor="FCE4D6")
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP_TOP = Alignment(wrap_text=True, vertical="top")
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _fill_table(ws, headers, widths, start_row=3, data_start=4):
    for j, (h, w) in enumerate(zip(headers, widths), 1):
        c = ws.cell(start_row, j, h)
        c.font = HEAD_FONT
        c.fill = FILL_HEAD
        c.alignment = CENTER
        c.border = BORDER
        ws.column_dimensions[c.column_letter].width = w
    ws.row_dimensions[start_row].height = 28
    return data_start


def _fit_row(ws, r, texts):
    lines = max(max(len(t or "") / 26.0 for t in texts), 1)
    ws.row_dimensions[r].height = min(300, max(42, lines * 16 + 10))


def main():
    import json

    pilot = json.loads((BASE / "weight_holdout2_20.json").read_text(encoding="utf-8"))["items"]
    v2 = json.loads((BASE / "scores_holdout2_20_v02.json").read_text(encoding="utf-8"))["scores"]
    v3 = json.loads((BASE / "scores_holdout2_20_v04.json").read_text(encoding="utf-8"))["scores"]
    items = sorted(pilot, key=lambda x: (-x["v2_level"], x["uid"]))

    wb = Workbook()
    ws = wb.active
    ws.title = "盲评表"
    ws.merge_cells("A1:G1")
    ws["A1"] = "信息权重 v0.4 holdout · 20 条盲评（先只看这一页）"
    ws["A1"].font = TITLE_FONT
    ws["A1"].fill = FILL_TITLE
    ws["A1"].alignment = Alignment(vertical="center", indent=1)
    ws.row_dimensions[1].height = 27
    ws.merge_cells("A2:G2")
    ws["A2"] = ("看不到模型预测。先读 D–E，独立在 F 选你的 W 带（W0–W4/RED），G 写一句理由。"
                "填完后再看「模型对照」sheet。")
    ws["A2"].font = Font(name="Microsoft YaHei", size=9, italic=True, color="555555")
    ws["A2"].alignment = Alignment(vertical="center", wrap_text=True, indent=1)
    ws.row_dimensions[2].height = 22

    headers = ["序号", "UID", "v2 重要度", "标题", "关键内容", "我的 W 带", "我的理由"]
    widths = [5, 7, 9, 30, 62, 11, 30]
    _fill_table(ws, headers, widths)
    for i, x in enumerate(items, 4):
        vals = [i - 3, x["uid"], x["v2_level"], x["title"], (x.get("content") or "").replace("\n", " "), "", ""]
        for j, val in enumerate(vals, 1):
            c = ws.cell(i, j, val)
            c.font = BODY_FONT
            c.border = BORDER
            c.alignment = CENTER if j in (1, 2, 3, 6) else WRAP_TOP
            if j in (6, 7):
                c.fill = FILL_INPUT
        _fit_row(ws, i, [x["title"], x.get("content") or ""])
    last = 3 + len(items)
    ws.freeze_panes = "D4"
    ws.auto_filter.ref = f"A3:G{last}"
    dv = DataValidation(type="list", formula1='"W0,W1,W2,W3,W4,RED"', allow_blank=True,
                        showErrorMessage=True, errorTitle="无效档位",
                        error="请选择 W0/W1/W2/W3/W4/RED")
    ws.add_data_validation(dv)
    dv.add(f"F4:F{last}")

    # 对照 sheet
    ws2 = wb.create_sheet("模型对照")
    ws2.merge_cells("A1:N1")
    ws2["A1"] = "模型对照（盲评填完后再看）— v0.2 vs v0.4 候选"
    ws2["A1"].font = TITLE_FONT
    ws2["A1"].fill = FILL_TITLE
    ws2["A1"].alignment = Alignment(vertical="center", indent=1)
    ws2.row_dimensions[1].height = 26
    h2 = ["序号", "UID", "v2", "v0.2 W", "v0.2 base", "v0.4 W", "v0.4 base",
          "是否改带", "v0.2 维度(P/M/I/F/D/E/K)", "v0.4 维度(P/M/I/F/D/E/K)",
          "v0.2 理由", "v0.4 理由", "标题", "正文"]
    w2 = [5, 7, 5, 8, 9, 8, 9, 8, 24, 24, 40, 40, 28, 55]
    _fill_table(ws2, h2, w2)
    for i, x in enumerate(items, 4):
        u = x["uid"]
        a, c = v2[u], v3[u]
        dif = a["weight"]["band"] != c["weight"]["band"]
        dims_a = f"{a['p']}/{a['m']}/{a['i']}/{a['f']}/{a['d']}/{a['e']}/{a['k']}"
        dims_c = f"{c['p']}/{c['m']}/{c['i']}/{c['f']}/{c['d']}/{c['e']}/{c['k']}"
        vals = [i - 3, u, x["v2_level"], a["weight"]["band"], a["weight"]["base"],
                c["weight"]["band"], c["weight"]["base"], "改带" if dif else "",
                dims_a, dims_c, a["why"], c["why"], x["title"],
                (x.get("content") or "").replace("\n", " ")]
        for j, val in enumerate(vals, 1):
            cell = ws2.cell(i, j, val)
            cell.font = BODY_FONT
            cell.border = BORDER
            cell.alignment = CENTER if j in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10) else WRAP_TOP
            if j == 8 and dif:
                cell.fill = FILL_DIFF
        _fit_row(ws2, i, [x["title"], x.get("content") or "", a["why"], c["why"]])
    ws2.freeze_panes = "D4"
    ws2.auto_filter.ref = f"A3:N{3 + len(items)}"

    # 说明
    ws3 = wb.create_sheet("说明")
    ws3.column_dimensions["A"].width = 120
    notes = [
        "holdout 盲评说明",
        "",
        "一、这是什么",
        "从 confirm2 的300条里排除已用过的60条pilot后，抽20条从未看过的样本；",
        "偏重高v2：v2=4 10条、v2=3 5条、v2=2 3条、v2=1 2条（seed 20261219，v2=5 已被pilot抽光）。",
        "v0.2 与 v0.4 已对这20条各自盲评；v0.4 只改 prompt 锚点，未改权重。",
        "",
        "二、你要做什么（先盲评，再看模型）",
        "1. 打开「盲评表」，只看 D 标题/E 关键内容。",
        "2. 在 F 列下拉选你判断的 W 带；G 列写一句理由（可选）。",
        "3. 20条都填完后再去「模型对照」sheet 看 v0.2/v0.4 的差异。",
        "4. 填完保存，告诉我“holdout 完成”。",
        "",
        "三、W带速查",
        "W3 模型级：可修订关键长期假设（行业规则/利润池/长期ROIC假设改变）",
        "W2 认知级：只更新知识/跟踪清单，不改估值（宏观数据、尚无微观传导政策）",
        "W1 留意级：低权重验证线索（一般表态、单一来源、一次性价格）",
        "W0：无新增可验证事实/纯行情/旧闻",
        "RED：欺诈、杠杆危机、永久损失等先调查",
        "",
        "四、注意",
        "这20条样本 v2=4 偏多、没有 v2=5；用于检验 v0.4 是否在新样本上更好、是否乱升档，",
        "不是全量代表样本。先盲评，避免被两版模型锚定。",
    ]
    for i, text in enumerate(notes, 1):
        c = ws3.cell(i, 1, text)
        c.font = Font(name="Microsoft YaHei", size=14 if i == 1 else 10,
                      bold=(i == 1 or text.startswith(("一、", "二、", "三、", "四、"))))
        c.alignment = Alignment(wrap_text=True, vertical="top")

    out = BASE / "holdout2_review_20.xlsx"
    wb.save(out)
    print("wrote", out)


if __name__ == "__main__":
    main()
