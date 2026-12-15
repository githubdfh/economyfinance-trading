"""构建300条 LLM 教师 W 标签集（confirm2 全量）并计算 embedding。"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from utils.embeddings import EmbeddingStore  # noqa: E402

BASE = ROOT / "analysis" / "info_weight"
OUT = BASE / "semantic"


def embed_norm(store, texts):
    arr = np.asarray(store.embed_texts(texts), dtype=np.float32)
    if np.isnan(arr).any():
        raise RuntimeError("embedding NaN")
    arr /= np.linalg.norm(arr, axis=1, keepdims=True) + 1e-9
    return arr


def main():
    items = json.loads((BASE / "weight_all300.json").read_text(encoding="utf-8"))["items"]
    scores = json.loads((BASE / "scores_all300_v02.json").read_text(encoding="utf-8"))["scores"]
    rows = []
    for x in items:
        s = scores[x["uid"]]
        rows.append({"uid": x["uid"], "title": x["title"], "content": x.get("content", ""),
                     "v2_level": x.get("v2_level"), "band": s["weight"]["band"],
                     "base": s["weight"]["base"],
                     "dims": {k: s[k] for k in "pmifdek"},
                     "has_new_fact": s["has_new_fact"], "micro_anchor": s["micro_anchor"],
                     "red_flag": s["red_flag"]})
    (OUT / "teacher300_labels.json").write_text(
        json.dumps({"meta": {"n": len(rows)}, "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    texts = [f"{x['title']} {(x.get('content') or '')[:500]}" for x in rows]
    qwen = EmbeddingStore(model_name="Qwen/Qwen3-Embedding-0.6B-Q",
                          cache_path=str(ROOT / "data" / "embedding_cache.db"),
                          model_path=str(ROOT.parent / "models" / "Qwen3-Embedding-0.6B-onnx"))
    bge = EmbeddingStore(model_name="BAAI/bge-small-zh-v1.5",
                         cache_path=str(ROOT / "data" / "embedding_cache.db"))
    t = time.time()
    Xq = embed_norm(qwen, texts)
    Xb = embed_norm(bge, texts)
    np.savez_compressed(OUT / "embeddings300.npz", qwen=Xq, bge=Xb,
                        uids=np.array([x["uid"] for x in rows]))
    print("teacher300 rows", len(rows), "embed", Xq.shape, Xb.shape, f"{time.time() - t:.1f}s")


if __name__ == "__main__":
    main()
