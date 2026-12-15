"""合并两轮人工复核（dev 20 + holdout 20）为 40 条带标签数据集，供误差分析/校准。"""
from __future__ import annotations

import json
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "analysis" / "info_weight"


def main():
    pilot = {x["uid"]: x for x in json.loads((BASE / "weight_pilot_60.json").read_text(encoding="utf-8"))["items"]}
    hold = {x["uid"]: x for x in json.loads((BASE / "weight_holdout_20.json").read_text(encoding="utf-8"))["items"]}
    v02 = json.loads((BASE / "scores_pilot_v02_clean_independent.json").read_text(encoding="utf-8"))["scores"]
    v02.update(json.loads((BASE / "scores_holdout20_v02.json").read_text(encoding="utf-8"))["scores"])

    rows = []
    wb = load_workbook(BASE / "review_pack_20_reviewed.xlsx", data_only=True)
    ws = wb["复核表"]
    for r in range(4, 24):
        u = ws.cell(r, 3).value
        band = ws.cell(r, 11).value or ws.cell(r, 7).value  # agree 时建议档为空，采用模型档
        rows.append({
            "uid": u, "split": "dev", "v2_level": pilot[u]["v2_level"],
            "human_band": band, "human_note": ws.cell(r, 12).value or "",
            "agree_flag": ws.cell(r, 10).value,
            "model_band": v02[u]["weight"]["band"], "base": v02[u]["weight"]["base"],
            **{k: v02[u][k] for k in "pmifdek"},
            "has_new_fact": v02[u]["has_new_fact"], "micro_anchor": v02[u]["micro_anchor"],
            "red_flag": v02[u]["red_flag"],
        })
    wb = load_workbook(BASE / "holdout_review_20_reviewed.xlsx", data_only=True)
    ws = wb["盲评表"]
    for r in range(4, 24):
        u = ws.cell(r, 2).value
        rows.append({
            "uid": u, "split": "holdout", "v2_level": hold[u]["v2_level"],
            "human_band": ws.cell(r, 6).value, "human_note": ws.cell(r, 7).value or "",
            "agree_flag": "",
            "model_band": v02[u]["weight"]["band"], "base": v02[u]["weight"]["base"],
            **{k: v02[u][k] for k in "pmifdek"},
            "has_new_fact": v02[u]["has_new_fact"], "micro_anchor": v02[u]["micro_anchor"],
            "red_flag": v02[u]["red_flag"],
        })
    out = {
        "meta": {"n": len(rows), "splits": {"dev": 20, "holdout": 20},
                 "description": "人工 W 标签；v0.2 clean_independent / holdout scores；dev agree=blank 时用模型W"},
        "rows": rows,
    }
    p = BASE / "human_labels_40.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", p, len(rows))
    # sanity print notes dev for R192/R068
    for u in ["R192", "R068", "R230", "R096"]:
        z = next(x for x in rows if x["uid"] == u)
        print(u, z["human_band"], z["human_note"])


if __name__ == "__main__":
    main()
