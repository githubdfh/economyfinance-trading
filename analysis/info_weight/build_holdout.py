"""从 confirm2 中排除 60 条 pilot，抽 20 条未见 holdout（偏重高 v2 档）。"""
from __future__ import annotations

import collections
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "analysis" / "rubric_eval" / "rubric_eval_confirm2_1215.json"
LABELS = ROOT / "analysis" / "rubric_eval" / "labels_confirm2_v2_pass1.json"
PILOT = ROOT / "analysis" / "info_weight" / "weight_pilot_60.json"
OUT = ROOT / "analysis" / "info_weight" / "weight_holdout_20.json"

# 偏重 v2=4（W2/W3 边界关键）并保留低档，固定 quota，seed 固定
QUOTA = {4: 10, 3: 5, 2: 3, 1: 2}
SEED = 20261219


def main():
    ev = json.loads(EVAL.read_text(encoding="utf-8"))["items"]
    lab = json.loads(LABELS.read_text(encoding="utf-8"))["labels"]
    used = {x["uid"] for x in json.loads(PILOT.read_text(encoding="utf-8"))["items"]}
    by = collections.defaultdict(list)
    for x in ev:
        if x["uid"] in used:
            continue
        by[lab[x["uid"]]["level"]].append(x)
    rng = random.Random(SEED)
    chosen = []
    for lv in [4, 3, 2, 1]:
        pool = sorted(by[lv], key=lambda z: z["uid"])
        rng.shuffle(pool)
        chosen.extend(pool[:QUOTA[lv]])
    for x in chosen:
        x["v2_level"] = lab[x["uid"]]["level"]
    out = {"meta": {"purpose": "unseen holdout after v0.3 dev tuning", "seed": SEED,
                    "quota": QUOTA, "excluded_pilot": True,
                    "source": "analysis/rubric_eval/rubric_eval_confirm2_1215.json",
                    "v2_labels": "analysis/rubric_eval/labels_confirm2_v2_pass1.json"},
           "items": chosen}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", OUT, "n=", len(chosen), "levels=", dict(collections.Counter(x["v2_level"] for x in chosen)))


if __name__ == "__main__":
    main()
