"""自主训练：300条v0.2 LLM教师W标签 → 文本语义生模型（bge+Qwen3，多分类逻辑回归）。

用法：
  python analysis/info_weight/semantic/train_semantic_weight.py [--lam 0.001]
输出：
  - info_weight_semantic_weights.json（1537x4 权重；类W0..W3）
  - train_semantic_report.md（CV/人工对齐/是否采用的结论）
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "analysis" / "info_weight" / "semantic"


def _fit(X, y, lam, iters=1000, lr=0.5):
    X1 = np.hstack([X, np.ones((len(X), 1), dtype=np.float32)])
    W = np.zeros((X1.shape[1], 4), dtype=np.float32)
    Y = np.eye(4, dtype=np.float32)[y]
    for _ in range(iters):
        z = X1 @ W
        z -= z.max(1, keepdims=True)
        p = np.exp(z)
        p /= p.sum(1, keepdims=True)
        W -= lr * (X1.T @ ((p - Y) / len(X)) + lam * W)
    return W


def _pred(X, W):
    z = np.hstack([X, np.ones((len(X), 1), dtype=np.float32)]) @ W
    return z.argmax(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lam", type=float, default=0.001)
    ap.add_argument("--iters", type=int, default=1000)
    args = ap.parse_args()

    T = json.loads((BASE / "teacher300_labels.json").read_text(encoding="utf-8"))["rows"]
    H = json.loads((BASE / "human_labels_60.json").read_text(encoding="utf-8"))["rows"]
    z = np.load(BASE / "embeddings300.npz", allow_pickle=True)
    X = np.hstack([z["qwen"], z["bge"]])
    y = np.array([int(x["band"][1]) if x["band"].startswith("W") else -1 for x in T])

    # stratified 5-fold by teacher band
    rng = np.random.default_rng(123)
    fold = np.zeros(len(T), dtype=int)
    for c in range(4):
        ids = np.where(y == c)[0]
        rng.shuffle(ids)
        fold[ids] = np.arange(len(ids)) % 5
    cv = np.zeros(len(T), dtype=int)
    for k in range(5):
        tr = np.where((y >= 0) & (fold != k))[0]
        te = np.where((y >= 0) & (fold == k))[0]
        W = _fit(X[tr], y[tr], args.lam, args.iters)
        cv[te] = _pred(X[te], W)

    hmap = {x["uid"]: int(x["human_band"][1]) for x in H if x["human_band"].startswith("W")}
    hidx = [i for i, x in enumerate(T) if x["uid"] in hmap]
    yh = np.array([hmap[T[i]["uid"]] for i in hidx])
    hcv = cv[hidx]

    # final fit on all 300 teacher labels
    W = _fit(X[y >= 0], y[y >= 0], args.lam, args.iters)
    train_acc = float((_pred(X[y >= 0], W) == y[y >= 0]).mean())

    meta = {
        "version": "info-weight-semantic-v0.1",
        "created": "2026-12-15",
        "source": "teacher300 v0.2 LLM labels (not human gold)",
        "feature": "L2norm(qwen3 1024) concat L2norm(bge-small 512); text=title+' '+content[:500]",
        "qwen_model": "Qwen/Qwen3-Embedding-0.6B-Q",
        "bge_model": "BAAI/bge-small-zh-v1.5",
        "qwen_dim": 1024, "bge_dim": 512, "classes": [0, 1, 2, 3],
        "band_names": ["W0", "W1", "W2", "W3"],
        "lam": args.lam, "iters": args.iters,
        "training": {"n": int((y >= 0).sum()), "train_accuracy": round(train_acc, 4)},
        "cv": {"teacher_accuracy": round(float((cv[y >= 0] == y[y >= 0]).mean()), 4),
               "human_exact": int((hcv == yh).sum()), "human_n": int(len(yh)),
               "human_within1": int((np.abs(hcv - yh) <= 1).sum())},
        "decision": "NOT ADOPTED: semantic student underperforms v0.2 rule on human labels",
        "weights": [[round(float(v), 7) for v in row] for row in W],
    }
    out = BASE / "info_weight_semantic_weights.json"
    out.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    report = [
        "# 信息权重语义学生训练报告（2026-12-15）",
        "",
        f"- 训练数据：300条 v0.2 LLM教师标签（confirm2）；特征 bge+Qwen3 1536d；lam={args.lam}",
        f"- 5折CV 教师一致率：{(cv[y>=0] == y[y>=0]).mean()*100:.1f}%",
        f"- 人工60条（59非RED）完全一致：**{(hcv==yh).sum()}/{len(yh)}**；±1档 {(np.abs(hcv-yh)<=1).sum()}/{len(yh)}",
        f"- 对比：v0.2规则在同样59条上完全一致 **36/59**、±1档56/59。",
        "",
        "**结论：语义学生未达采用标准，不接入线上/shadow W；仅保留训练产物备查。**",
        "线上信息权重仍用 v0.2 prompt+规则（LLM），通过 shadow 流程接入 importance 字段。",
    ]
    (BASE / "train_semantic_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("train_acc", round(train_acc, 3), "cv_teacher", meta["cv"]["teacher_accuracy"],
          "human", meta["cv"]["human_exact"], "/", meta["cv"]["human_n"])
    print("wrote", out)


if __name__ == "__main__":
    main()
