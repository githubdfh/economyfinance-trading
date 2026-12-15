"""为60条人工W标签计算 bge-small + Qwen3 embedding（1536d，L2 normalized）。"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from utils.embeddings import EmbeddingStore  # noqa: E402

BASE = ROOT / "analysis" / "info_weight" / "semantic"


def embed_norm(store, texts):
    arr = np.asarray(store.embed_texts(texts), dtype=np.float32)
    if np.isnan(arr).any():
        raise RuntimeError("embedding contains NaN")
    arr /= np.linalg.norm(arr, axis=1, keepdims=True) + 1e-9
    return arr


def main():
    rows = json.loads((BASE / "human_labels_60.json").read_text(encoding="utf-8"))["rows"]
    texts = [f"{x['title']} {(x.get('content') or '')[:500]}" for x in rows]
    qwen = EmbeddingStore(model_name="Qwen/Qwen3-Embedding-0.6B-Q",
                          cache_path=str(ROOT / "data" / "embedding_cache.db"),
                          model_path=str(ROOT.parent / "models" / "Qwen3-Embedding-0.6B-onnx"))
    bge = EmbeddingStore(model_name="BAAI/bge-small-zh-v1.5",
                         cache_path=str(ROOT / "data" / "embedding_cache.db"))
    t = time.time()
    Xq = embed_norm(qwen, texts)
    Xb = embed_norm(bge, texts)
    print("embedded", Xq.shape, Xb.shape, f"{time.time() - t:.1f}s")
    np.savez_compressed(BASE / "embeddings60.npz", qwen=Xq, bge=Xb,
                        uids=np.array([x["uid"] for x in rows]))
    print("wrote", BASE / "embeddings60.npz")


if __name__ == "__main__":
    main()
