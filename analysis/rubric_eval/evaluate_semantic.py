"""评估「规则 v1.5 + 可选语义校准」在独立 LLM 标注集上的表现。

用法：
    python analysis/rubric_eval/evaluate_semantic.py \
      --eval analysis/rubric_eval/rubric_eval_confirm2_1215.json \
      --labels analysis/rubric_eval/labels_confirm2_pass1.json

失败/缺模型时打印原因并退出，不会把不完整的语义结果当评测结果。
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from utils.rubric_v1 import RUBRIC_VERSION, classify as rule_classify  # noqa: E402
from utils.rubric_semantic import SemanticRubric  # noqa: E402

from evaluate_eval import _metrics  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--eval",
        default=str(ROOT / "analysis" / "rubric_eval" / "rubric_eval_confirm2_1215.json"),
    )
    parser.add_argument(
        "--labels",
        default=str(ROOT / "analysis" / "rubric_eval" / "labels_confirm2_pass1.json"),
    )
    parser.add_argument("--rule-weight", type=float, default=0.2)
    parser.add_argument("--json-out", default="")
    args = parser.parse_args()

    eval_doc = json.loads(Path(args.eval).read_text(encoding="utf-8"))
    labels_doc = json.loads(Path(args.labels).read_text(encoding="utf-8"))
    labels = labels_doc["labels"]
    items = eval_doc["items"]
    sem = SemanticRubric(rule_weight=args.rule_weight)
    if not sem.available:
        raise SystemExit(f"语义校准不可用: {sem.error}")

    y_true, y_pred = [], []
    for x in items:
        r = rule_classify(x["title"], x["content"])
        s = sem.classify(x["title"], x["content"], rule_level=r.level)
        if s is None:
            raise SystemExit("语义校准中途返回 None，停止评测以免算错")
        y_true.append(int(labels[x["uid"]]["level"]))
        y_pred.append(int(s.level))

    stratum_n = collections.Counter(x["strata_level"] for x in items)
    weights = [x["stratum_population"] / stratum_n[x["strata_level"]] for x in items]
    m = _metrics(y_true, y_pred)
    mw = _metrics(y_true, y_pred, weights)

    print(f"rubric_v1={RUBRIC_VERSION}  semantic_rule_weight={args.rule_weight}  n={len(items)}")
    print(f"exact={m['accuracy'] * 100:.1f}%  ±1={m['within1'] * 100:.1f}%  "
          f"macroF1={m['macro_f1']:.3f}")
    print(f"[抽样加权→全库估计] exact={mw['accuracy'] * 100:.1f}%  "
          f"±1={mw['within1'] * 100:.1f}%  macroF1={mw['macro_f1']:.3f}")

    if args.json_out:
        out = {
            "method": "rubric_v1 + semantic (bge+Qwen3 logistic, rule_weight)",
            "rubric_version": RUBRIC_VERSION,
            "rule_weight": args.rule_weight,
            "labels_file": args.labels,
            "unweighted": m,
            "weighted": mw,
        }
        Path(args.json_out).write_text(
            json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"wrote {args.json_out}")


if __name__ == "__main__":
    main()
