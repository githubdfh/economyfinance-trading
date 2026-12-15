"""训练重要性 Rubric 的可选语义校准器（bge + Qwen3 embedding 逻辑回归）。

训练数据是 `analysis/rubric_eval/` 的三套 qwen4-max LLM 标注集（共 900 条）：
默认全部用于最终权重；`--cross-val` 会做按数据集留一的三折检查。

特征：分别 L2 归一化 Qwen3(1024d)、bge-small(512d) → concat → 1536d。
模型：多分类逻辑回归（numpy，全批梯度下降；无 sklearn / scipy 依赖）。
输出：rubric_semantic_weights.json（线上 SemanticRubric 读取）。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from utils.embeddings import EmbeddingStore  # noqa: E402

DEFAULT_SETS = [
    ("rubric_eval_1215.json", "labels_final.json"),
    ("rubric_eval_fresh_1215.json", "labels_fresh_pass1.json"),
    ("rubric_eval_confirm_1215.json", "labels_confirm_pass1.json"),
]
DEFAULT_OUT = ROOT / "analysis" / "rubric_eval" / "rubric_semantic_weights.json"


def _load_sets(base: Path):
    items: list[dict] = []
    levels: list[int] = []
    names: list[str] = []
    for eval_name, labels_name in DEFAULT_SETS:
        ev = json.loads((base / eval_name).read_text(encoding="utf-8"))
        lab = json.loads((base / labels_name).read_text(encoding="utf-8"))
        for item in ev["items"]:
            items.append({
                "title": item["title"],
                "content": item["content"],
            })
            levels.append(int(lab["labels"][item["uid"]]["level"]) - 1)
        names.append(eval_name)
    return items, np.asarray(levels, dtype=np.int64), names


def _embed_normalized(store: EmbeddingStore, items: list[dict]) -> np.ndarray:
    texts = [f"{x['title']} {x['content']}" for x in items]
    vecs = store.embed_texts(texts)
    if any(v is None for v in vecs):
        raise RuntimeError("存在空 embedding（模型缺失或加载失败）")
    arr = np.asarray(vecs, dtype=np.float32)
    arr /= np.linalg.norm(arr, axis=1, keepdims=True) + 1e-9
    return arr


def _train_softmax(X: np.ndarray, y: np.ndarray, lam: float, iters: int, lr: float):
    X = np.hstack([X, np.ones((len(X), 1), dtype=np.float32)])
    W = np.zeros((X.shape[1], 5), dtype=np.float32)
    Y = np.eye(5, dtype=np.float32)[y]
    for _ in range(iters):
        z = X @ W
        z -= z.max(axis=1, keepdims=True)
        p = np.exp(z)
        p /= p.sum(axis=1, keepdims=True)
        W -= lr * (X.T @ ((p - Y) / len(X)) + lam * W)
    return W


def _predict_proba(X: np.ndarray, W: np.ndarray) -> np.ndarray:
    X = np.hstack([X, np.ones((len(X), 1), dtype=np.float32)])
    z = X @ W
    z -= z.max(axis=1, keepdims=True)
    p = np.exp(z)
    return p / p.sum(axis=1, keepdims=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--qwen-model-name", default="Qwen/Qwen3-Embedding-0.6B-Q")
    parser.add_argument("--bge-model-name", default="BAAI/bge-small-zh-v1.5")
    parser.add_argument(
        "--qwen-model-path",
        default=str(ROOT.parent / "models" / "Qwen3-Embedding-0.6B-onnx"),
    )
    parser.add_argument("--cache", default=str(ROOT / "data" / "embedding_cache.db"))
    parser.add_argument("--lam", type=float, default=3e-4)
    parser.add_argument("--iters", type=int, default=1500)
    parser.add_argument("--lr", type=float, default=0.8)
    parser.add_argument("--cross-val", action="store_true")
    args = parser.parse_args()

    base = ROOT / "analysis" / "rubric_eval"
    items, y, set_names = _load_sets(base)
    print(f"training items: {len(items)}; classes: {np.bincount(y, minlength=5).tolist()}", flush=True)

    qwen = EmbeddingStore(
        model_name=args.qwen_model_name,
        cache_path=args.cache,
        model_path=args.qwen_model_path,
    )
    bge = EmbeddingStore(model_name=args.bge_model_name, cache_path=args.cache)
    t = time.time()
    Xq = _embed_normalized(qwen, items)
    Xb = _embed_normalized(bge, items)
    X = np.hstack([Xq, Xb])
    print(f"embeddings: qwen {Xq.shape[1]}d + bge {Xb.shape[1]}d; {time.time() - t:.1f}s", flush=True)

    if args.cross_val:
        # 按数据集留一（每套 300 条）
        for i in range(3):
            te = np.arange(i * 300, (i + 1) * 300)
            tr = np.setdiff1d(np.arange(len(X)), te)
            W = _train_softmax(X[tr], y[tr], args.lam, args.iters, args.lr)
            pred = _predict_proba(X[te], W).argmax(axis=1)
            print(f"  CV leave set {i + 1} ({set_names[i]}): {(pred == y[te]).mean() * 100:.1f}%")

    W = _train_softmax(X, y, args.lam, args.iters, args.lr)
    train_acc = float((_predict_proba(X, W).argmax(axis=1) == y).mean())
    doc = {
        "schema": "rubric_semantic_v1",
        "created": "2026-12-15",
        "label_source": "qwen4-max LLM labels (not human gold)",
        "train_sets": set_names,
        "n_train": int(len(items)),
        "feature": "L2norm(qwen3) concat L2norm(bge-small); text=title+' '+content[:500]",
        "qwen_model": args.qwen_model_name,
        "bge_model": args.bge_model_name,
        "qwen_dim": int(Xq.shape[1]),
        "bge_dim": int(Xb.shape[1]),
        "classes": [1, 2, 3, 4, 5],
        "weights": [[round(float(v), 7) for v in row] for row in W],
        "training": {
            "method": "multinomial logistic regression, full-batch GD (numpy)",
            "lam": args.lam, "iters": args.iters, "lr": args.lr,
            "train_accuracy": round(train_acc, 4),
        },
    }
    out = Path(args.out)
    out.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size / 1024:.0f} KB); train_acc={train_acc:.3f}")


if __name__ == "__main__":
    main()
