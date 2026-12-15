"""从 confirm2 排除 pilot60 与 holdout1 20 后，抽第二批未见 holdout 20 条。"""
from __future__ import annotations

import collections
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "analysis" / "rubric_eval" / "rubric_eval_confirm2_1215.json"
LABELS = ROOT / "analysis" / "rubric_eval" / "labels_confirm2_v2_pass1.json"
PILOT = ROOT / "analysis" / "info_weight" / "weight_pilot_60.json"
H1 = ROOT / "analysis" / "info_weight" / "weight_holdout_20.json"
OUT = ROOT / "analysis" / "info_weight" / "weight_holdout2_20.json"

QUOTA = {4: 10, 3: 5, 2: 3, 1: 2}
SEED = 20261220


def main():
    ev = json.loads(EVAL.read_text(encoding="utf-8"))["items"]
    lab = json.loads(LABELS.read_text(encoding="utf-8"))["labels"]
    used = set()
    for p in (PILOT, H1):
        used |= {x["uid"] for x in json.loads(p.read_text(encoding="utf-8"))["items"]}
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
    out = {"meta": {"purpose": "second unseen holdout for v0.4 vs v0.2", "seed": SEED,
                    "quota": QUOTA, "excluded": ["weight_pilot_60", "weight_holdout_20"],
                    "source": "analysis/rubric_eval/rubric_eval_confirm2_1215.json",
                    "v2_labels": "analysis/rubric_eval/labels_confirm2_v2_pass1.json"},
           "items": chosen}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", OUT, "n=", len(chosen), "levels=", dict(collections.Counter(x["v2_level"] for x in chosen)))


if __name__ == "__main__":
    main()
