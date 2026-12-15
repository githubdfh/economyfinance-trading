"""汇总第二批 unseen holdout（20条盲评），判定 v0.4 是否优于 v0.2。"""
from __future__ import annotations

import json
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "analysis" / "info_weight"


def _bn(b):
    return 5 if b == "RED" else int(b[1])


def _kappa(model, user):
    K = 6
    O = [[0] * K for _ in range(K)]
    for a, b in zip(model, user):
        O[a][b] += 1
    n = sum(map(sum, O))
    rs = [sum(O[i]) for i in range(K)]
    cs = [sum(O[i][j] for i in range(K)) for j in range(K)]
    w = [[((i - j) / (K - 1)) ** 2 for j in range(K)] for i in range(K)]
    obs = sum(w[i][j] * O[i][j] for i in range(K) for j in range(K))
    exp = sum(w[i][j] * rs[i] * cs[j] / n for i in range(K) for j in range(K))
    kq = 1 - obs / exp
    obs0 = sum(O[i][i] for i in range(K)) / n
    exp0 = sum(rs[i] * cs[i] for i in range(K)) / n ** 2
    return kq, (obs0 - exp0) / (1 - exp0)


def main():
    wb = load_workbook(BASE / "holdout2_review_20_reviewed.xlsx", data_only=True)
    ws = wb["盲评表"]
    human = {ws.cell(r, 2).value: ws.cell(r, 6).value for r in range(4, 24)}
    v2 = json.loads((BASE / "scores_holdout2_20_v02.json").read_text(encoding="utf-8"))["scores"]
    v4 = json.loads((BASE / "scores_holdout2_20_v04.json").read_text(encoding="utf-8"))["scores"]
    pilot = {x["uid"]: x for x in json.loads((BASE / "weight_holdout2_20.json").read_text(encoding="utf-8"))["items"]}

    def met(s):
        ex = sum(s[u]["weight"]["band"] == human[u] for u in human)
        w1 = sum(abs(_bn(s[u]["weight"]["band"]) - _bn(human[u])) <= 1 for u in human)
        kq, ku = _kappa([_bn(s[u]["weight"]["band"]) for u in human], [_bn(human[u]) for u in human])
        return ex, w1, kq, ku

    m2, m4 = met(v2), met(v4)
    changed = [u for u in human if v2[u]["weight"]["band"] != v4[u]["weight"]["band"]]
    fixed = [u for u in human if v2[u]["weight"]["band"] != human[u] and v4[u]["weight"]["band"] == human[u]]
    broken = [u for u in human if v2[u]["weight"]["band"] == human[u] and v4[u]["weight"]["band"] != human[u]]
    # combined with earlier 40 human labels
    labels40 = json.loads((BASE / "human_labels_40.json").read_text(encoding="utf-8"))["rows"]
    H40 = {r["uid"]: r["human_band"] for r in labels40}
    v2_40 = {r["uid"]: r["model_band"] for r in labels40}
    v4_40 = {r["uid"]: json.loads((BASE / "scores_human40_v04.json").read_text(encoding="utf-8"))["scores"][r["uid"]]["weight"]["band"] for r in labels40}
    H60 = dict(H40); H60.update(human)
    V2_60 = dict(v2_40); V2_60.update({u: v2[u]["weight"]["band"] for u in human})
    V4_60 = dict(v4_40); V4_60.update({u: v4[u]["weight"]["band"] for u in human})
    ex2 = sum(V2_60[u] == H60[u] for u in H60); ex4 = sum(V4_60[u] == H60[u] for u in H60)
    w12 = sum(abs(_bn(V2_60[u]) - _bn(H60[u])) <= 1 for u in H60)
    w14 = sum(abs(_bn(V4_60[u]) - _bn(H60[u])) <= 1 for u in H60)

    lines = [
        "# 第二批 unseen holdout 盲评回执（2026-12-15）",
        "",
        "用户先盲评 20 条 holdout2（`holdout2_review_20_reviewed.xlsx`），再对照 v0.2/v0.4。",
        "样本：排除 pilot60+holdout1 后剩余220条抽20条；v2=4:10,3:5,2:3,1:2（seed 20261220）。",
        "",
        "## 结果：v0.4 未能优于 v0.2，保持 shadow v0.2",
        "",
        "| 指标 | v0.2 | v0.4 候选 |",
        "|---|---:|---:|",
        f"| 完全一致 | {m2[0]}/20 = {m2[0]/20*100:.1f}% | {m4[0]}/20 = {m4[0]/20*100:.1f}% |",
        f"| ±1 档内 | {m2[1]}/20 = {m2[1]/20*100:.1f}% | {m4[1]}/20 = {m4[1]/20*100:.1f}% |",
        f"| 二次加权 kappa | {m2[2]:.3f} | {m4[2]:.3f} |",
        f"| 未加权 kappa | {m2[3]:.3f} | {m4[3]:.3f} |",
        "",
        "分布：用户 W0 4/W1 6/W2 8/W3 2；v0.2 W0 3/W1 11/W2 6；v0.4 W0 4/W1 12/W2 4。",
        "两版都没有给出 W3，用户给了2条（R173、R286）。",
        "",
        "### 改带明细（共5条）",
        "",
        "v0.4 相对 v0.2 只改了5条：修正 R155、R277；改错 R128、R196；R173 从 W1→W2 仍错但距离缩小。",
        "净精确率 +0（9→9）；±1 从18→19。",
        "",
        "- v0.2 的11条错：R011,R155,R173,R242,R247,R265,R277,R282,R283,R286,R288",
        "- v0.4 的11条错：R011,R128,R173,R196,R242,R247,R265,R282,R283,R286,R288",
        "",
        "### 三次复核合计（60条：dev20 + holdout1 20 + holdout2 20）",
        "",
        f"- v0.2 完全一致 **{ex2}/60 = {ex2/60*100:.1f}%**，±1 档内 **{w12}/60 = {w12/60*100:.1f}%**",
        f"- v0.4 完全一致 **{ex4}/60 = {ex4/60*100:.1f}%**，±1 档内 **{w14}/60 = {w14/60*100:.1f}%**",
        "",
        "v0.4 的 ±1 稍好，但精确率与 v0.2 相同；按“只有优于 v0.2 才考虑切换”的约定，不切换。",
        "v0.4 在第二 holdout 上的目标是补足 W3，但两版都没有给出 W3，说明现有锚点仍未解决顶部识别问题。",
        "",
        "## 建议",
        "",
        "- 最终采用 **v0.2** 作为 shadow 基线；v0.4 归档为未采用候选。",
        "- 不再用同批 60 条标签继续调权重/锚点（已多次过拟合）。若还要推进，需新数据与更明确的 W3 判据或实际结果验证。",
    ]
    (BASE / "holdout2_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (BASE / "holdout2_results.json").write_text(json.dumps({
        "human": human, "v02": {"exact": m2[0], "within1": m2[1], "quadratic_kappa": round(m2[2], 3), "unweighted_kappa": round(m2[3], 3)},
        "v04": {"exact": m4[0], "within1": m4[1], "quadratic_kappa": round(m4[2], 3), "unweighted_kappa": round(m4[3], 3)},
        "changed": changed, "fixed": fixed, "broken": broken,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("v0.2", m2, "v0.4", m4, "changed", changed, "fixed", fixed, "broken", broken)
    print("combined v0.2", ex2, w12, "v0.4", ex4, w14)


if __name__ == "__main__":
    main()
