"""重要性 Rubric 的可选语义校准器（type5-v1.5-s）。

规则版 `utils.rubric_v1.classify` 快且可解释，但对“公司产品发布/行业供需/官员表态”
这类语义边界覆盖率低。这里用 qwen4-max 离线标注的 900 条样本训练一个小型逻辑回归
（bge-small-zh 512d + Qwen3-Embedding-0.6B 1024d，各自 L2 归一化后拼接）。

- 只用于离线标注过的重要性分类实验；不调用 LLM。
- 模型权重在 `analysis/rubric_eval/rubric_semantic_weights.json`。
- 需要本机 Qwen3-Embedding-0.6B ONNX 目录；缺失/缓存异常 → predict_proba 返回 None，
  调用方应自动降级回 `rubric_v1.classify`（铁律 15）。
- 默认不启用；scheduler 由 `importance_rubric.semantic.enabled` 控制。

三折（按数据集留一）eval：74.7% / 73.3% / 75.3%（未加权；见 analysis/rubric_eval/README.md）。
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from loguru import logger

from utils.embeddings import EmbeddingStore
from utils.rubric_v1 import RubricResult

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WEIGHTS = ROOT / "analysis" / "rubric_eval" / "rubric_semantic_weights.json"
DEFAULT_QWEN_PATH = ROOT.parent / "models" / "Qwen3-Embedding-0.6B-onnx"


class SemanticRubric:
    """加载权重，按 [qwen3, bge] embedding 做 5 档分类。"""

    def __init__(
        self,
        weights_path: str = "",
        bge_model_name: str | None = None,
        qwen_model_name: str | None = None,
        qwen_model_path: str = "",
        cache_path: str = "",
        rule_weight: float = 0.2,
    ):
        self.available = False
        self.error = ""
        self._bge = None
        self._qwen = None
        self._w = None
        self.rule_weight = float(rule_weight)

        path = Path(weights_path) if weights_path else DEFAULT_WEIGHTS
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
            weights = np.asarray(meta["weights"], dtype=np.float32)
            expected = int(meta["qwen_dim"]) + int(meta["bge_dim"]) + 1
            if weights.ndim != 2 or weights.shape != (expected, 5):
                raise ValueError(f"权重形状不对: {weights.shape} != ({expected}, 5)")
            bge_name = bge_model_name or meta.get("bge_model") or "BAAI/bge-small-zh-v1.5"
            qwen_name = qwen_model_name or meta.get("qwen_model") or "Qwen/Qwen3-Embedding-0.6B-Q"
            cache = cache_path or str(ROOT / "data" / "embedding_cache.db")
            qwen_path = qwen_model_path or str(DEFAULT_QWEN_PATH)

            self._bge = EmbeddingStore(model_name=bge_name, cache_path=cache)
            self._qwen = EmbeddingStore(
                model_name=qwen_name, cache_path=cache, model_path=qwen_path
            )
            self._w = weights
            self.meta = meta
            self.available = True
            logger.info(f"[重要性] 语义校准器已加载: {path.name} ({expected - 1}d)")
        except Exception as e:  # 缺失权重/依赖 → 保持不可用，由调用方降级
            self.error = str(e)
            self.available = False
            logger.debug(f"[重要性] 语义校准器不可用，将退回规则: {e}")

    def predict_proba(self, title: str, content: str = "") -> np.ndarray | None:
        """返回长度 5 的概率；任何 embedding 缺失/异常都返回 None（可降到规则）。"""
        if not self.available or self._w is None:
            return None
        try:
            text = f"{(title or '').strip()} {(content or '')[:500]}".strip()
            q = self._qwen.embed_texts([text])[0]
            b = self._bge.embed_texts([text])[0]
            if q is None or b is None:
                return None
            q = np.asarray(q, dtype=np.float32)
            b = np.asarray(b, dtype=np.float32)
            q = q / (np.linalg.norm(q) + 1e-9)
            b = b / (np.linalg.norm(b) + 1e-9)
            x = np.concatenate([q, b, np.ones(1, dtype=np.float32)])
            logits = x @ self._w
            logits -= float(logits.max())
            p = np.exp(logits)
            return p / p.sum()
        except Exception as e:
            self.error = str(e)
            logger.debug(f"[重要性] 语义校准不可用，本轮退回规则: {e}")
            return None

    def classify(
        self, title: str, content: str = "", rule_level: int | None = None
    ) -> RubricResult | None:
        p = self.predict_proba(title, content)
        if p is None:
            return None
        if rule_level is not None and self.rule_weight:
            p = p.copy()
            if 1 <= int(rule_level) <= 5:
                p[int(rule_level) - 1] += self.rule_weight
        level = int(np.argmax(p)) + 1
        conf = "high" if float(np.max(p)) >= 0.6 else "medium"
        return RubricResult(
            level,
            "语义校准",
            f"bge+Qwen3 embedding 逻辑回归；最高概率 {float(np.max(p)):.2f}",
            conf,
        )
