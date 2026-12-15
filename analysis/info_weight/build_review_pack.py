"""生成 20 条信息权重人工复核包：全部 W2/W3（12条）+ 4条W1 + 4条W0（种子固定）。"""
from __future__ import annotations

import csv
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "analysis" / "info_weight"


def main():
    pilot = {x["uid"]: x for x in json.loads(
        (BASE / "weight_pilot_60.json").read_text(encoding="utf-8"))["items"]}
    scores = json.loads(
        (BASE / "scores_pilot_v02_clean_independent.json").read_text(encoding="utf-8"))["scores"]
    hi = [u for u in scores if scores[u]["weight"]["band"] in ("W2", "W3")]
    w1 = sorted(u for u in scores if scores[u]["weight"]["band"] == "W1")
    w0 = sorted(u for u in scores if scores[u]["weight"]["band"] == "W0")
    rng = random.Random(20261215)
    chosen = hi + rng.sample(w1, 4) + rng.sample(w0, 4)

    columns = ["uid", "v2_level", "w_band", "w_base", "P", "M", "I", "F", "D", "E", "K",
               "has_new_fact", "micro_anchor", "red_flag", "title", "content_snippet",
               "model_why", "review_agree", "review_band", "review_note"]
    rows = []
    for u in chosen:
        x, s = pilot[u], scores[u]
        rows.append({
            "uid": u, "v2_level": x["v2_level"], "w_band": s["weight"]["band"],
            "w_base": s["weight"]["base"],
            **{k.upper(): s[k] for k in "pmifdek"},
            "has_new_fact": s["has_new_fact"], "micro_anchor": s["micro_anchor"],
            "red_flag": s["red_flag"], "title": x["title"],
            "content_snippet": (x.get("content") or "")[:260].replace("\n", " "),
            "model_why": s["why"], "review_agree": "", "review_band": "", "review_note": "",
        })

    csv_path = BASE / "review_pack_20.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(rows)

    md = ["# 信息权重 v0.2 — 20 条复核包", "",
          "抽样：clean_independent 分数里的全部 W2/W3（12条）+ 随机4条W1 + 随机4条W0（seed 20261215）。",
          "复核：先自己读 title/content，再看 W；在 CSV 的 review_agree（同意/边界/不同意）、",
          "review_band（你的W带）、review_note 填。W4=0；这是 agent 初筛，不是独立人工 gold。", "",
          "| uid | v2 | W | base | P/M/I/F/D/E/K | title | model why |",
          "|---|---:|---|---:|---|---|---|"]
    for r in rows:
        md.append(
            f"| {r['uid']} | {r['v2_level']} | {r['w_band']} | {r['w_base']} | "
            f"{r['P']}/{r['M']}/{r['I']}/{r['F']}/{r['D']}/{r['E']}/{r['K']} | "
            f"{r['title'].replace('|', '｜')} | {r['model_why'].replace('|', '｜')} |"
        )
    md_path = BASE / "review_pack_20.md"
    md_path.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"wrote {csv_path} ({len(rows)} rows) and {md_path}")


if __name__ == "__main__":
    main()
