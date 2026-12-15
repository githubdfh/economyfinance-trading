"""复盘信息权重 v0.2 的 60 条 pilot：clean 分布、v2 关系、复测一致性与权重敏感性。"""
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


def _bands(scores, uids):
    return collections.Counter(scores[u]["weight"]["band"] for u in uids)


def main():
    pilot = json.loads((BASE / "weight_pilot_60.json").read_text(encoding="utf-8"))["items"]
    v2 = {x["uid"]: x["v2_level"] for x in pilot}
    clean = json.loads((BASE / "scores_pilot_v02_clean.json").read_text(encoding="utf-8"))["scores"]
    repeat = json.loads((BASE / "scores_pilot_v02_clean_repeat.json").read_text(encoding="utf-8"))["scores"]
    indep = json.loads((BASE / "scores_pilot_v02_clean_independent.json").read_text(encoding="utf-8"))["scores"]
    uids = list(clean)

    print("clean bands:", dict(_bands(clean, uids)))
    print("clean_repeat bands:", dict(_bands(repeat, uids)))
    print("independent bands:", dict(_bands(indep, uids)))
    print("v2 crosstab (clean, rows v2):")
    for lv in [1, 2, 3, 4, 5]:
        c = collections.Counter(clean[u]["weight"]["band"] for u in uids if v2[u] == lv)
        print(lv, [c.get(b, 0) for b in ["W0", "W1", "W2", "W3"]])

    b = np.array([clean[u]["weight"]["base"] for u in uids])
    br = np.array([repeat[u]["weight"]["base"] for u in uids])
    bi = np.array([indep[u]["weight"]["base"] for u in uids])
    print("v2 vs clean W Spearman:", round(_spearman(np.array([v2[u] for u in uids]), b), 2))
    print("clean vs repeat: band agree",
          round(sum(clean[u]["weight"]["band"] == repeat[u]["weight"]["band"] for u in uids)
                / len(uids) * 100, 1),
          "Spearman", round(_spearman(b, br), 2),
          "top10 overlap", len(set(np.argsort(-b)[:10]) & set(np.argsort(-br)[:10])))
    print("clean vs independent: band agree",
          round(sum(clean[u]["weight"]["band"] == indep[u]["weight"]["band"] for u in uids)
                / len(uids) * 100, 1),
          "Spearman", round(_spearman(b, bi), 2),
          "top10 overlap", len(set(np.argsort(-b)[:10]) & set(np.argsort(-bi)[:10])))

    dims = np.array([[indep[u][k] for k in "pmifd"] for u in uids], dtype=float)
    schemes = {
        "current P30/M15/I20/F25/D10": [.30, .15, .20, .25, .10],
        "value F-heavy": [.20, .10, .20, .40, .10],
        "macro P40/M20": [.40, .20, .15, .20, .05],
        "equal": [.2, .2, .2, .2, .2],
        "P-heavy": [.35, .10, .20, .25, .10],
    }
    ref = dims @ np.array(schemes["current P30/M15/I20/F25/D10"])
    for name, w in schemes.items():
        v = dims @ np.array(w)
        print(f"{name}: Spearman {_spearman(v, ref):.2f}, top10 overlap "
              f"{len(set(np.argsort(-v)[:10]) & set(np.argsort(-ref)[:10]))}")


if __name__ == "__main__":
    main()
