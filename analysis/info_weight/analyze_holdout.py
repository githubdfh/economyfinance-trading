"""汇总 unseen holdout 20 条盲评，对比 v0.2 / v0.3，并生成 holdout_summary.md。"""
from __future__ import annotations

import json
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "analysis" / "info_weight"


def _bn(b):
    if b == "RED":
        return 5
    return int(b[1])


def _kappa(model, user, weighted=True):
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
    wb = load_workbook(BASE / "holdout_review_20_reviewed.xlsx", data_only=True)
    ws = wb["盲评表"]
    human, notes = {}, {}
    for r in range(4, 24):
        u = ws.cell(r, 2).value
        human[u] = ws.cell(r, 6).value
        notes[u] = ws.cell(r, 7).value or ""
    v2 = json.loads((BASE / "scores_holdout20_v02.json").read_text(encoding="utf-8"))["scores"]
    v3 = json.loads((BASE / "scores_holdout20_v03.json").read_text(encoding="utf-8"))["scores"]
    pilot = {x["uid"]: x for x in json.loads((BASE / "weight_holdout_20.json").read_text(encoding="utf-8"))["items"]}

    def metrics(s):
        ex = sum(s[u]["weight"]["band"] == human[u] for u in human)
        w1 = sum(abs(_bn(s[u]["weight"]["band"]) - _bn(human[u])) <= 1 for u in human)
        nonred = [u for u in human if human[u] != "RED" and s[u]["weight"]["band"] != "RED"]
        m = [_bn(s[u]["weight"]["band"]) for u in nonred]
        y = [_bn(human[u]) for u in nonred]
        return ex, w1, _kappa(m, y, True), _kappa(m, y, False), nonred

    m2 = metrics(v2)
    m3 = metrics(v3)
    changed = [u for u in human if v2[u]["weight"]["band"] != v3[u]["weight"]["band"]]
    fixed = [u for u in human if v2[u]["weight"]["band"] != human[u] and v3[u]["weight"]["band"] == human[u]]
    broken = [u for u in human if v2[u]["weight"]["band"] == human[u] and v3[u]["weight"]["band"] != human[u]]
    dis2 = [u for u in human if v2[u]["weight"]["band"] != human[u]]
    dis3 = [u for u in human if v3[u]["weight"]["band"] != human[u]]

    lines = [
        "# unseen holdout 20 条盲评回执（2026-12-15）",
        "",
        "复核人：用户；**先盲评后看模型对照**（复核表 F/G 列）。",
        "样本：从 confirm2 排除 60 条 pilot 后抽 20 条；v2=4:10, 3:5, 2:3, 1:2（seed 20261219；v2=5 已用尽）。",
        "模型：v0.2 clean_independent（c8461f...）与 v0.3 prompt-only candidate（70f5c6...）；权重/阈值未变。",
        "",
        "## 结果",
        "",
        "| 指标 | v0.2 | v0.3 候选 |",
        "|---|---:|---:|",
        f"| 完全一致 | **{m2[0]}/20 = {m2[0]/20*100:.1f}%** | {m3[0]}/20 = {m3[0]/20*100:.1f}% |",
        f"| ±1 档内 | **{m2[1]}/20 = {m2[1]/20*100:.1f}%** | {m3[1]}/20 = {m3[1]/20*100:.1f}% |",
        f"| 二次加权 kappa（非RED n={len(m2[4])}） | **{m2[2]:.3f}** | {m3[2]:.3f} |",
        f"| 未加权 kappa | **{m2[3]:.3f}** | {m3[3]:.3f} |",
        "| v2=4 的10条完全一致 | **6/10** | 4/10 |",
        "",
        "**结论：v0.3 候选被 holdout 否决，不采用；保持 v0.2 为 shadow 基线。**",
        "",
        "- dev（前20条）上 v0.3 从75%→90%；但 holdout 从 **65%→50%**，dev 提升是过拟合。",
        f"- v0.3 在 holdout 只改了 **{len(changed)}/20** 条带，且**全部改错**（v0.2全对标、v0.3改错）："
        + "、".join(f"{u}({v2[u]['weight']['band']}→{v3[u]['weight']['band']}, 用户{human[u]})" for u in changed) + "。",
        f"- v0.3 修复了 v0.2 的 **{len(fixed)}/7** 条分歧；新增 **{len(broken)}** 条错误。",
        "",
        "## v0.2 的 7 条不同意（holdout）",
        "",
        "| UID | v2 | 用户 W | v0.2 W | 用户理由 |",
        "|---|---:|---:|---:|---|",
    ]
    for u in sorted(dis2):
        lines.append(f"| {u} | {pilot[u]['v2_level']} | {human[u]} | {v2[u]['weight']['band']} | {notes[u].replace('|','｜')} |")
    lines += [
        "",
        "## 看不出的信号（供后续，不立刻改）",
        "",
        "- 用户给 W3 的 R064（香港黄金交易中心）、R187（公募股票类产品费率上限）在 v0.2 均是 W2；",
        "  不是此前 dev 中“中央会议”那类，说明“重大制度/长期规则”的外延仍不稳定。",
        "- W2 的 R177（澳洲联储卖金）、R250（固定资产投资）模型给 W1；W1 的 R017、R127 模型给 W0；",
        "  R193 用户W1而模型W2——边界既有上调也有下调，不能只用“提高P/制度”一条规则修。",
        "- R273 是 RED，双方一致。",
        "- 仅一位复核人、n=20、v2=4偏重且无v2=5；单次盲评也有个人尺度差异，不能当 gold。",
        "",
        "## 决定与下一步",
        "",
        "- **废弃 v0.3 候选，不切 shadow**；`utils/information_weight` 和 shadow 仍用 v0.2。",
        "- v0.2 在两次复核（dev 15/20、holdout 13/20）合计 28/40=70% 完全一致；±1 档 39/40。",
        "  说明**连续分/±1档可参考，带级精确判断仍不稳**；不能把 W 带回写 importance。",
        "- 不再据现有20条继续拟合同一套锚点。若要继续改，必须另取新样本；当前先保持 shadow。",
    ]
    (BASE / "holdout_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (BASE / "holdout_results.json").write_text(json.dumps({
        "v02": {"exact": m2[0], "within1": m2[1], "quadratic_kappa": round(m2[2], 3), "unweighted_kappa": round(m2[3], 3)},
        "v03": {"exact": m3[0], "within1": m3[1], "quadratic_kappa": round(m3[2], 3), "unweighted_kappa": round(m3[3], 3)},
        "human": human, "notes": notes, "v02_disagreements": dis2, "v03_disagreements": dis3,
        "v03_changed": changed, "v03_fixed": fixed, "v03_broken": broken,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("v0.2 exact", m2[0], "within1", m2[1], "kq", round(m2[2], 3), "k", round(m2[3], 3))
    print("v0.3 exact", m3[0], "within1", m3[1], "kq", round(m3[2], 3), "k", round(m3[3], 3))
    print("v0.3 changed", changed, "fixed", fixed, "broken", broken)


if __name__ == "__main__":
    main()
