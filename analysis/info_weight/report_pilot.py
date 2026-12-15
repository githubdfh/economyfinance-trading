"""复盘信息权重 v0.2 的 60 条 pilot：分布、v2 关系、第二遍稳定性、权重敏感性。"""
from __future__ import annotations

import collections
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "analysis" / "info_weight"


def _rank(a):
    return np.argsort(np.argsort(a))


def _spearman(a, b):
    return float(np.corrcoef(_rank(a), _rank(b))[0, 1])


def main():
    pilot = json.loads((BASE / "weight_pilot_60.json").read_text(encoding="utf-8"))["items"]
    p1 = json.loads((BASE / "scores_pilot_v02.json").read_text(encoding="utf-8"))["scores"]
    p2 = json.loads((BASE / "scores_pilot_v02_pass2.json").read_text(encoding="utf-8"))["scores"]
    v2 = {x["uid"]: x["v2_level"] for x in pilot}
    uids = list(p1)

    print("bands pass1:", dict(collections.Counter(p1[u]["weight"]["band"] for u in uids)))
    print("bands pass2:", dict(collections.Counter(p2[u]["weight"]["band"] for u in uids)))
    print("v2 crosstab (rows v2, cols W0..W3):")
    for lv in [1, 2, 3, 4, 5]:
        c = collections.Counter(p1[u]["weight"]["band"] for u in uids if v2[u] == lv)
        print(lv, [c.get(b, 0) for b in ["W0", "W1", "W2", "W3"]])

    b1 = np.array([p1[u]["weight"]["base"] for u in uids])
    b2 = np.array([p2[u]["weight"]["base"] for u in uids])
    print("v2 vs W Spearman:", round(_spearman(np.array([v2[u] for u in uids]), b1), 2))
    print("pass1 vs pass2: band agree",
          round(sum(p1[u]["weight"]["band"] == p2[u]["weight"]["band"] for u in uids)
                / len(uids) * 100, 1),
          "W Spearman", round(_spearman(b1, b2), 2),
          "top10 overlap", len(set(np.argsort(-b1)[:10]) & set(np.argsort(-b2)[:10])))

    dims = np.array([[p1[u][k] for k in "pmifd"] for u in uids], dtype=float)
    base_schemes = {
        "current P30/M15/I20/F25/D10": [.30, .15, .20, .25, .10],
        "value F-heavy": [.20, .10, .20, .40, .10],
        "macro P40/M20": [.40, .20, .15, .20, .05],
        "equal": [.2, .2, .2, .2, .2],
        "P-heavy": [.35, .10, .20, .25, .10],
    }
    ref = dims @ np.array(base_schemes["current P30/M15/I20/F25/D10"])
    for name, w in base_schemes.items():
        v = dims @ np.array(w)
        print(f"{name}: Spearman {_spearman(v, ref):.2f}, top10 overlap "
              f"{len(set(np.argsort(-v)[:10]) & set(np.argsort(-ref)[:10]))}")


if __name__ == "__main__":
    main()
