"""本地语义向量（bge-small-zh-v1.5，fastembed / ONNX Runtime）。

用途：去重 topic 层的语义余弦 —— 解决「同一事件、措辞完全不同」的重复。
- 模型：BAAI/bge-small-zh-v1.5（512 维，中文，约 90MB，本地推理，不联网不花钱）
- 缓存：sqlite（data/embedding_cache.db），key = sha1(model|text)，一次算好长期复用
- 降级：fastembed / 模型不可用 → available=False，调用方退回纯词面规则

依赖：pip install fastembed（首次加载会从 HF 镜像下载模型；
      国内网络可设 HF_ENDPOINT=https://hf-mirror.com，模块内已默认）
"""
from __future__ import annotations

import hashlib
import os
import sqlite3
import threading
from array import array
from pathlib import Path
from typing import List, Optional

# 国内网络默认走 HF 镜像（在 import fastembed 之前设置）
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

_DEFAULT_MODEL = "BAAI/bge-small-zh-v1.5"
_DEFAULT_CACHE = "./data/embedding_cache.db"


class EmbeddingStore:
    """文本 → 向量的本地 store（惰性加载模型 + 内存/磁盘两级缓存）。"""

    def __init__(
        self,
        model_name: str = _DEFAULT_MODEL,
        cache_path: str = _DEFAULT_CACHE,
        threshold: float = 0.82,
        model_path: str = "",
    ):
        self.model_name = model_name
        self.cache_path = Path(cache_path)
        self.threshold = float(threshold)
        self.model_path = model_path or ""
        self.available = False
        self._model = None
        self._mem: dict = {}
        self._lock = threading.Lock()
        self._conn = None
        try:
            self._conn = self._open_cache()
            self.available = True  # 缓存可用即视为可用；模型按需加载
        except Exception:
            self._conn = None
            self.available = False

    # ------------------------------------------------------------ 缓存
    def _open_cache(self):
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.cache_path), check_same_thread=False)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS embeddings ("
            "key TEXT PRIMARY KEY, model TEXT, dim INTEGER, vec BLOB, ts REAL)"
        )
        conn.commit()
        return conn

    def _key(self, text: str) -> str:
        h = hashlib.sha1()
        h.update(self.model_name.encode("utf-8"))
        h.update(b"|")
        h.update(text.encode("utf-8"))
        return h.hexdigest()

    def _cache_get(self, key: str) -> Optional[List[float]]:
        if self._conn is None:
            return None
        try:
            row = self._conn.execute("select vec from embeddings where key=?", (key,)).fetchone()
            if row and row[0]:
                a = array("f")
                a.frombytes(row[0])
                return list(a)
        except Exception:
            return None
        return None

    def _cache_put(self, key: str, vec: List[float]):
        if self._conn is None:
            return
        try:
            import time as _t
            blob = array("f", vec).tobytes()
            self._conn.execute(
                "insert or replace into embeddings(key, model, dim, vec, ts) values (?,?,?,?,?)",
                (key, self.model_name, len(vec), blob, _t.time()),
            )
            self._conn.commit()
        except Exception:
            pass

    # ------------------------------------------------------------ 模型
    def _load_model(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            try:
                from fastembed import TextEmbedding

                if self.model_path:
                    # 本地目录（含 config/tokenizer/onnx），用于 Qwen3-Embedding 这类
                    # fastembed 没有内置下载布局的模型
                    self._model = TextEmbedding(
                        model_name=self.model_name, specific_model_path=self.model_path
                    )
                else:
                    self._model = TextEmbedding(model_name=self.model_name)
            except Exception:
                self._model = False
        return self._model

    # ------------------------------------------------------------ API
    def embed_texts(self, texts: List[str]) -> List[Optional[List[float]]]:
        """批量：命中缓存的直接用，未命中的批量编码后写缓存。"""
        out: List[Optional[List[float]]] = [None] * len(texts)
        keys = []
        misses = []
        for i, t in enumerate(texts):
            t = (t or "").strip()
            if not t:
                continue
            k = self._key(t)
            keys.append((i, k))
            cached = self._mem.get(k)
            if cached is None:
                cached = self._cache_get(k)
            if cached is not None:
                self._mem[k] = cached
                out[i] = cached
            else:
                misses.append((i, k, t))
        if misses:
            model = self._load_model()
            if not model:
                return out
            try:
                vecs = list(model.embed([t for _, _, t in misses]))
            except Exception:
                return out
            for (i, k, _), v in zip(misses, vecs):
                vec = [float(x) for x in v]
                self._mem[k] = vec
                self._cache_put(k, vec)
                out[i] = vec
        return out

    def embed_one(self, text: str) -> Optional[List[float]]:
        if not text or not text.strip():
            return None
        return self.embed_texts([text])[0]


def cosine(a: Optional[List[float]], b: Optional[List[float]]) -> Optional[float]:
    if not a or not b or len(a) != len(b):
        return None
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    if na <= 0 or nb <= 0:
        return None
    return dot / (na ** 0.5 * nb ** 0.5)
