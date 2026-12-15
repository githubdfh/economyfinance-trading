"""构建100条 LLM 教师W标签集（pilot60 + holdout1 20 + holdout2 20，均v0.2 clean prompt）。"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "analysis" / "info_weight"
OUT = BASE / "semantic"


def main():
    sets = [
        ("weight_pilot_60.json", "scores_pilot_v02_clean_independent.json"),
        ("weight_holdout_20.json", "scores_holdout20_v02.json"),
        ("weight_holdout2_20.json", "scores_holdout2_20_v02.json"),
    ]
    rows = []
    for inp, sc in sets:
        items = json.loads((BASE / inp).read_text(encoding="utf-8"))["items"]
        scores = json.loads((BASE / sc).read_text(encoding="utf-8"))["scores"]
        for x in items:
            s = scores[x["uid"]]
            rows.append({
                "uid": x["uid"], "title": x["title"], "content": x.get("content", ""),
                "band": s["weight"]["band"], "base": s["weight"]["base"],
                "dims": {k: s[k] for k in "pmifdek"},
                "has_new_fact": s["has_new_fact"], "micro_anchor": s["micro_anchor"],
                "red_flag": s["red_flag"],
            })
    (OUT / "teacher100_labels.json").write_text(json.dumps({"meta": {"n": len(rows)}, "rows": rows},
                                                           ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote teacher100_labels.json", len(rows))


if __name__ == "__main__":
    main()
