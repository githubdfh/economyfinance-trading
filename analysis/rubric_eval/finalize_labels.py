"""把三次 qwen4-max 标注合成 final gold。

规则：
- pass1 == pass2 → 采用该标签（283/300 一致）；
- 不一致 → 看 pass3：三者多数一致则取多数；
- 三方各执一词（1 条）→ 取 pass1（原主标注）。
"""
from __future__ import annotations

import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "analysis" / "rubric_eval"


def load(name: str) -> dict:
    return json.loads((BASE / name).read_text(encoding="utf-8"))


def main() -> None:
    eval_doc = load("rubric_eval_1215.json")
    items = eval_doc["items"]
    a = load("labels_pass1.json")["labels"]
    b = load("labels_pass2.json")["labels"]
    c = load("labels_pass3_disputes.json")["labels"]

    out_labels = {}
    methods = collections.Counter()
    for item in items:
        uid = item["uid"]
        l1, l2 = a[uid]["level"], b[uid]["level"]
        if l1 == l2:
            chosen = a[uid]
            method = "agreed"
        else:
            l3 = c[uid]["level"]
            votes = collections.Counter([l1, l2, l3])
            top, count = votes.most_common(1)[0]
            if count >= 2:
                chosen = a[uid] if l1 == top else (b[uid] if l2 == top else c[uid])
                method = "majority"
            else:
                chosen = a[uid]
                method = "tie_pass1"
        out_labels[uid] = {
            **chosen,
            "votes": [l1, l2, c[uid]["level"] if uid in c else None],
            "method": method,
        }
        methods[method] += 1

    out = {
        "meta": {
            "created": "2026-12-15",
            "model": "qwen4-max",
            "prompt_sha": load("labels_pass1.json")["meta"].get("prompt_sha"),
            "sources": [
                "labels_pass1.json",
                "labels_pass2.json",
                "labels_pass3_disputes.json",
            ],
            "method": "pass1==pass2 用一致标签；否则取 pass1/2/3 多数；三方各异取 pass1",
            "distribution": {str(k): v for k, v in sorted(collections.Counter(
                v["level"] for v in out_labels.values()).items())},
            "methods": dict(methods),
        },
        "labels": out_labels,
    }
    path = BASE / "labels_final.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {path}")
    print("distribution", out["meta"]["distribution"])
    print("methods", dict(methods))


if __name__ == "__main__":
    main()
