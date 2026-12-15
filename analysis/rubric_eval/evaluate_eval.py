"""评估 rubric_v1 在独立 LLM 标注评测集上的表现。

用法：
    python analysis/rubric_eval/evaluate_eval.py --split dev
    python analysis/rubric_eval/evaluate_eval.py --split holdout --show-errors 0

输出：总体准确率、±1 星率、macro-F1、按真实等级的 precision/recall/F1、
混淆矩阵、按分层抽样加权的总体指标（估计全库 12 月分布上的表现）。
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from utils.rubric_v1 import RUBRIC_VERSION, classify  # noqa: E402


def _safe_div(a: float, b: float) -> float:
    return a / b if b else 0.0


def _metrics(y_true: list[int], y_pred: list[int], weights: list[float] | None = None) -> dict:
    """返回精确率/召回/F1（按真实类）+ 总体指标；weights 给定时为加权估计。"""
    if weights is None:
        weights = [1.0] * len(y_true)
    labels = [1, 2, 3, 4, 5]
    confusion = {t: {p: 0.0 for p in labels} for t in labels}
    for t, p, w in zip(y_true, y_pred, weights):
        confusion[t][p] += w
    total = sum(weights)
    per = {}
    for c in labels:
        tp = confusion[c][c]
        fp = sum(confusion[t][c] for t in labels if t != c)
        fn = sum(confusion[c][p] for p in labels if p != c)
        precision = _safe_div(tp, tp + fp)
        recall = _safe_div(tp, tp + fn)
        f1 = _safe_div(2 * precision * recall, precision + recall)
        per[c] = {"precision": precision, "recall": recall, "f1": f1, "support": confusion[c][c] + fn}
    correct = sum(confusion[c][c] for c in labels)
    within1 = sum(confusion[t][p] for t in labels for p in labels if abs(t - p) <= 1)
    macro_f1 = sum(per[c]["f1"] for c in labels) / len(labels)
    weighted_f1 = sum(per[c]["f1"] * per[c]["support"] for c in labels) / total if total else 0.0
    return {
        "n": len(y_true),
        "accuracy": _safe_div(correct, total),
        "within1": _safe_div(within1, total),
        "macro_f1": macro_f1,
        "weighted_f1": weighted_f1,
        "per_level": per,
        "confusion": confusion,
        "total_weight": total,
        "true_dist": {c: per[c]["support"] for c in labels},
    }


def _fmt_pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--eval", default=str(ROOT / "analysis" / "rubric_eval" / "rubric_eval_1215.json")
    )
    parser.add_argument(
        "--labels", default=str(ROOT / "analysis" / "rubric_eval" / "labels_pass1.json")
    )
    parser.add_argument("--split", choices=["dev", "holdout", "all"], default="dev")
    parser.add_argument("--show-errors", type=int, default=30)
    parser.add_argument("--json-out", default="")
    args = parser.parse_args()

    eval_doc = json.loads(Path(args.eval).read_text(encoding="utf-8"))
    labels_doc = json.loads(Path(args.labels).read_text(encoding="utf-8"))
    labels = labels_doc["labels"]
    items = eval_doc["items"]
    if args.split != "all":
        items = [x for x in items if x["split"] == args.split]
    if any(x["uid"] not in labels for x in items):
        missing = [x["uid"] for x in items if x["uid"] not in labels]
        raise SystemExit(f"缺标签 {len(missing)} 条: {missing[:10]}")

    y_true = [int(labels[x["uid"]]["level"]) for x in items]
    y_pred = []
    for x in items:
        r = classify(x["title"], x["content"])
        x["_pred_level"] = r.level
        x["_pred_rule"] = r.rule
        x["_pred_conf"] = r.confidence
        y_pred.append(r.level)

    # 分层权重：按抽样时预测等级分层，层权重=N_h/n_h(当前 split)
    # 这是「估计全库 12 月分布上的表现」，不是当前模型预测层的比例。
    stratum_n = collections.Counter(x["strata_level"] for x in items)
    weights = [x["stratum_population"] / stratum_n[x["strata_level"]] for x in items]
    m = _metrics(y_true, y_pred)
    mw = _metrics(y_true, y_pred, weights)

    print(f"rubric_v1={RUBRIC_VERSION}  split={args.split}  n={m['n']}  labels={args.labels}")
    print(f"exact={_fmt_pct(m['accuracy'])}  ±1={_fmt_pct(m['within1'])}  "
          f"macroF1={m['macro_f1']:.3f}")
    print(f"[抽样加权→全库估计] exact={_fmt_pct(mw['accuracy'])}  ±1={_fmt_pct(mw['within1'])}  "
          f"macroF1={mw['macro_f1']:.3f}")
    print("\n真实等级分布(未加权):", {k: int(v) for k, v in m["true_dist"].items()})
    print("真实等级分布(加权估计):", {k: int(round(v)) for k, v in mw["true_dist"].items()})
    print("预测等级分布(未加权):", dict(sorted(collections.Counter(y_pred).items())))

    print("\nper-level (unweighted):")
    print("lvl   P      R      F1     support")
    for c in (1, 2, 3, 4, 5):
        p = m["per_level"][c]
        print(f"{c}   {p['precision']:.3f}  {p['recall']:.3f}  {p['f1']:.3f}  {int(p['support']):4d}")

    print("\nconfusion (rows=LLM label, cols=rubric_v1 prediction):")
    print("     " + "".join(f"{c:>6d}" for c in (1, 2, 3, 4, 5)) + "   total")
    for t in (1, 2, 3, 4, 5):
        row = m["confusion"][t]
        print(f"{t}    " + "".join(f"{int(row[p]):6d}" for p in (1, 2, 3, 4, 5))
              + f"   {int(sum(row.values())):4d}")

    # 按规则命中汇总：准确率靠后的规则
    by_rule = collections.defaultdict(lambda: {"n": 0, "correct": 0, "err": collections.Counter()})
    for x, t, p in zip(items, y_true, y_pred):
        d = by_rule[(x["_pred_level"], x["_pred_rule"])]
        d["n"] += 1
        d["correct"] += int(t == p)
        if t != p:
            d["err"][(t, p)] += 1
    print("\nby predicted rule (n>=3, sorted by errors):")
    for (lv, rule), d in sorted(by_rule.items(), key=lambda kv: -(kv[1]["n"] - kv[1]["correct"])):
        if d["n"] < 3 or d["correct"] == d["n"]:
            continue
        errs = ", ".join(f"真{t}→预{p}×{n}" for (t, p), n in d["err"].most_common(4))
        print(f"  {d['correct']:3d}/{d['n']:<3d} L{lv} {rule}  [{errs}]")

    if args.show_errors:
        errors = [(x, t, p) for x, t, p in zip(items, y_true, y_pred) if t != p]
        print(f"\nerrors ({len(errors)}/{m['n']}):")
        for x, t, p in errors[: args.show_errors]:
            reason = labels[x["uid"]].get("reason", "")
            print(f"- {x['uid']} [{x['split']}] 真{t}→预{p} {x['_pred_rule']} "
                  f"({x['source']}) {x['title'][:80]}")
            print(f"    LLM: {reason}")
        if len(errors) > args.show_errors:
            print(f"... 还有 {len(errors) - args.show_errors} 条错误（--show-errors N 查看）")

    if args.json_out:
        out = {
            "rubric_version": RUBRIC_VERSION,
            "split": args.split,
            "labels_file": args.labels,
            "unweighted": m,
            "weighted": mw,
            "by_rule": {
                f"L{lv}/{rule}": {
                    "n": d["n"], "correct": d["correct"],
                    "errors": {f"{t}->{p}": n for (t, p), n in d["err"].items()},
                }
                for (lv, rule), d in by_rule.items()
            },
            "errors": [
                {
                    "uid": x["uid"], "split": x["split"], "true": t, "pred": p,
                    "rule": x["_pred_rule"], "title": x["title"],
                    "llm_reason": labels[x["uid"]].get("reason", ""),
                }
                for x, t, p in zip(items, y_true, y_pred) if t != p
            ],
        }
        Path(args.json_out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nwrote {args.json_out}")


if __name__ == "__main__":
    main()
