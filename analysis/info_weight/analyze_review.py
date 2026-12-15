"""汇总 20 条人工复核（review_pack_20_reviewed.xlsx）并生成 review_summary.md。"""
from __future__ import annotations

import json
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "analysis" / "info_weight"


def _band_n(b: str | None):
    if b and b.startswith("W") and b[1:].isdigit():
        return int(b[1:])
    return None


def _kappa(model, user, weighted: bool):
    """Cohen kappa; weighted='linear' or 'quadratic' (here brute force over 0-4)."""
    K = 5
    O = [[0] * K for _ in range(K)]
    for a, b in zip(model, user):
        O[a][b] += 1
    n = sum(map(sum, O))
    rs = [sum(O[i]) for i in range(K)]
    cs = [sum(O[i][j] for i in range(K)) for j in range(K)]
    if weighted:
        w = [[(abs(i - j) / (K - 1)) ** 2 for j in range(K)] for i in range(K)]
        obs = sum(w[i][j] * O[i][j] for i in range(K) for j in range(K))
        exp = sum(w[i][j] * rs[i] * cs[j] / n for i in range(K) for j in range(K))
        return 1 - obs / exp
    obs = sum(O[i][i] for i in range(K)) / n
    exp = sum(rs[i] * cs[i] for i in range(K)) / n ** 2
    return (obs - exp) / (1 - exp)


def main():
    path = BASE / "review_pack_20_reviewed.xlsx"
    wb = load_workbook(path, data_only=True)
    ws = wb["复核表"]
    rows = []
    for r in range(4, 24):
        row = {
            "uid": ws.cell(r, 3).value,
            "priority": ws.cell(r, 2).value,
            "model": ws.cell(r, 7).value,
            "base": ws.cell(r, 8).value,
            "agree": ws.cell(r, 10).value,
            "user_band": ws.cell(r, 11).value,
            "note": ws.cell(r, 12).value or "",
        }
        if row["agree"] == "同意" and not row["user_band"]:
            row["user_band"] = row["model"]
        rows.append(row)

    filled = [x for x in rows if x["agree"]]
    blank = [x["uid"] for x in rows if not x["agree"]]
    disagreements = [x for x in filled if x["agree"] == "不同意"]
    exact = sum(x["model"] == x["user_band"] for x in filled)
    within1 = sum(abs(_band_n(x["model"]) - _band_n(x["user_band"])) <= 1 for x in filled)
    m = [_band_n(x["model"]) for x in filled]
    u = [_band_n(x["user_band"]) for x in filled]
    kq = _kappa(m, u, True)
    kl = _kappa(m, u, False)
    high = [x for x in filled if x["priority"] == "先看"]
    low = [x for x in filled if x["priority"] == "后看"]
    up = [x for x in disagreements if _band_n(x["user_band"]) > _band_n(x["model"])]
    down = [x for x in disagreements if _band_n(x["user_band"]) < _band_n(x["model"])]

    lines = [
        "# 20 条人工复核回执（2026-12-15）",
        "",
        "复核人：用户（人工层，在复核工作簿中逐条填写）；评分：`scores_pilot_v02_clean_independent.json`（prompt_sha `c8461f29934f61f1`）。",
        "",
        "## 回收与一致性",
        "",
        f"- 回收 **{len(filled)}/20**；未填：**{', '.join(blank) if blank else '无'}**。",
        f"- **完全一致 {exact}/{len(filled)} = {exact/len(filled)*100:.1f}%**；边界 {sum(x['agree']=='边界' for x in filled)}；不同意 {len(disagreements)}。",
        f"- **±1 档内 {within1}/{len(filled)} = {within1/len(filled)*100:.1f}%**；二次加权 kappa {kq:.3f}，未加权 kappa {kl:.3f}。",
        f"- 高优先级（原 W2/W3，{len(high)} 条已填）：{sum(x['agree']=='同意' for x in high)}/{len(high)} 同意；全部 ±1 内。",
        f"- 后看（原 W1/W0，{len(low)} 条）：{sum(x['agree']=='同意' for x in low)}/{len(low)} 同意；±1 内 {sum(abs(_band_n(x['model'])-_band_n(x['user_band']))<=1 for x in low)}/{len(low)}。",
        f"- 分歧方向：用户调高 {len(up)} 条，调低 {len(down)} 条。",
        "",
        "## 5 条不同意清单",
        "",
        "| UID | 模型 W | 用户 W | 方向 | 用户理由 |",
        "|---|---:|---:|---|---|",
    ]
    for x in disagreements:
        d = _band_n(x["user_band"]) - _band_n(x["model"])
        lines.append(
            f"| {x['uid']} | {x['model']} | {x['user_band']} | {'↑' if d>0 else '↓'} {abs(d)} | {x['note']} |"
        )
    lines += [
        "",
        "## 复核读出的信号（待下一版验证，不直接改线上）",
        "",
        "1. **高层战略/系统性风险被模型低估**：R068（政治局会议）、R230（证监会内幕交易规则）、R192（中央经济工作会议化债）用户均给 W3。模型以“会议部署非规则/征求意见未落地/缺企业数据”为由给 P2、D2 → W2/W1；用户认为这体现了长期战略优先级或系统性风险指导思想。若坚持政治经济学为主干，需要重写 P/D 对“中央级方向/制度”的锚点。",
        "2. **新增事实闸门对官方新表态过严**：R096（商务部回应美方出口管制新规）模型以 `has_new_fact=false` 判 W0；用户认为“明确了政府对高新技术产业的态度”应 W1。可能是“新增事实”与“新增官方立场”没有区分。",
        "3. **行情综述不应因顺带提及政策事件升档**：R162（美股收盘，正文大量为指数/个股涨跌，Fed 加息为背景）模型 W2，用户 W1；需要按“本条主体和新增信息焦点”判断，而非只要出现“加息”就按 M3。",
        "4. **低档位和 W3 基本被认可，分界主要在 W2**：原 W3 R299 同意；低档 8 条里 6 同意、2 条也只上调到 W1；无边界。问题集中在“宏观/制度类到底 W2 还是 W3”。",
        "",
        "## 下一步（未实施）",
        "",
        "- 先只改 **prompt 的 P/D/新增事实/行情综述锚点**，不调 30/15/20/25/10 权重（n=19 单复核人，不足以拟合权重）。",
        "- 用 v0.3 候选 prompt 重跑 60 条 clean pilot；看这 19 条一致率是否提升、且不能整体漂移。",
        "- 把 R291 的复核补上后再定是否采用；固定这 19 条为 dev 集，不把调参结果当 holdout 验收。",
    ]
    (BASE / "review_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (BASE / "review_results.json").write_text(json.dumps({
        "reviewed": len(filled), "blank": blank, "exact": exact, "exact_rate": round(exact/len(filled)*100, 1),
        "within1": within1, "quadratic_kappa": round(kq, 3), "unweighted_kappa": round(kl, 3),
        "disagreements": disagreements, "rows": rows,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"filled={len(filled)} blank={blank} exact={exact}/{len(filled)} ({exact/len(filled)*100:.1f}%) "
          f"within1={within1}/{len(filled)} kq={kq:.3f} k={kl:.3f}")


if __name__ == "__main__":
    main()
