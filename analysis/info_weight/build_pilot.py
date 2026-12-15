"""从 confirm2 的 v2.0 标签抽 60 条信息权重打样（每级 12 条，seed 20261215）。"""
from __future__ import annotations

import argparse
import collections
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EVAL = ROOT / "analysis" / "rubric_eval" / "rubric_eval_confirm2_1215.json"
DEFAULT_LABELS = ROOT / "analysis" / "rubric_eval" / "labels_confirm2_v2_pass1.json"
DEFAULT_OUT = ROOT / "analysis" / "info_weight" / "weight_pilot_60.json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", default=str(DEFAULT_EVAL))
    ap.add_argument("--labels", default=str(DEFAULT_LABELS))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--seed", type=int, default=20261215)
    ap.add_argument("--per-level", type=int, default=12)
    args = ap.parse_args()

    ev = json.loads(Path(args.eval).read_text(encoding="utf-8"))["items"]
    lab = json.loads(Path(args.labels).read_text(encoding="utf-8"))["labels"]
    by = collections.defaultdict(list)
    for x in ev:
        by[lab[x["uid"]]["level"]].append(x)

    rng = random.Random(args.seed)
    chosen = []
    for lv in [1, 2, 3, 4, 5]:
        pool = list(by[lv])
        rng.shuffle(pool)
        chosen.extend(pool[:args.per_level])
    for x in chosen:
        x["v2_level"] = lab[x["uid"]]["level"]

    out = {
        "meta": {
            "purpose": "stratified weight-score pilot",
            "seed": args.seed,
            "quota": {lv: args.per_level for lv in [1, 2, 3, 4, 5]},
            "source": "analysis/rubric_eval/rubric_eval_confirm2_1215.json",
            "v2_labels": "analysis/rubric_eval/labels_confirm2_v2_pass1.json",
        },
        "items": chosen,
    }
    p = Path(args.out)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {p} ({len(chosen)} items)")


if __name__ == "__main__":
    main()
