"""合并 60 条人工 W 标签（dev20+holdout1 20+holdout2 20）+ 原始文本，供语义权重训练。"""
from __future__ import annotations

import json
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "analysis" / "info_weight"
OUT = BASE / "semantic"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = json.loads((BASE / "human_labels_40.json").read_text(encoding="utf-8"))["rows"]
    labels40 = {r["uid"]: r for r in rows}
    wb = load_workbook(BASE / "holdout2_review_20_reviewed.xlsx", data_only=True)
    ws = wb["盲评表"]
    h2 = {ws.cell(r, 2).value: ws.cell(r, 6).value for r in range(4, 24)}
    items = {}
    for f in ["human_input_40.json", "weight_holdout2_20.json"]:
        for x in json.loads((BASE / f).read_text(encoding="utf-8"))["items"]:
            items[x["uid"]] = x
    h2_scores = json.loads((BASE / "scores_holdout2_20_v02.json").read_text(encoding="utf-8"))["scores"]

    out = []
    for u in list(labels40) + list(h2):
        if u in labels40:
            r = labels40[u]
            band = r["human_band"]
            note = r.get("human_note", "")
            split = r["split"]
            model_band = r["model_band"]
        else:
            band = h2[u]
            note = ""
            split = "holdout2"
            model_band = h2_scores[u]["weight"]["band"]
        x = items[u]
        out.append({"uid": u, "split": split, "human_band": band, "human_note": note,
                    "model_band_v02": model_band, "title": x["title"],
                    "content": x.get("content", "")})
    (OUT / "human_labels_60.json").write_text(json.dumps({"meta": {"n": len(out)}, "rows": out},
                                                         ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", OUT / "human_labels_60.json", "n=", len(out))


if __name__ == "__main__":
    main()
