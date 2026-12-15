# 重要性 Rubric 离线评测（v1.5 / v2.0 历史）

> **历史资料**：当前标准已是 [Rubric v3.0（W 唯一主判定）](../../docs/importance-rubric.md)；
> v2.0 归档 [docs/importance-rubric-v2.0.md](../../docs/importance-rubric-v2.0.md)，
> v1.1 归档 [docs/importance-rubric-v1.1.md](../../docs/importance-rubric-v1.1.md)。
> 本页的 v1.5 准确率和 v2.0 重标是旧标准的评测，**不是当前线上 W 的成绩**。

## 数据集（4×300，互不相交）

| 集合 | seed | 用途 | 标签 |
|---|---:|---|---|
| `rubric_eval_1215` | 20261215 | tune1 | qwen4-max 两遍+争议第三遍 |
| `rubric_eval_fresh_1215` | 20261216 | tune2 | qwen4-max 单遍 |
| `rubric_eval_confirm_1215` | 20261217 | 阶段确认 | qwen4-max 单遍 |
| `rubric_eval_confirm2_1215` | 20261218 | **最终盲测** | qwen4-max 单遍 |

抽样按当时 `rubric_v1` 预测等级分层（80/70/70/45/35），排除前面集合与 annotation 40 条 URL。
指标同时报未加权（样本准确率）与按 `N_h/n_h` 反加权的全库估计。

## 最终结果（v1.5 / confirm2，n=300）

| 方案 | 未加权 | 加权 |
|---|---:|---:|
| v1.4 基线 | 55.7% | 62.6% |
| 规则 v1.5 | 62.7% | 67.9% |
| **v1.5 + 语义校准** | **76.0%** | **81.6%** |

- ±1 星率：88.0% / 93.6%；旧 20 条人工复验 18/20。
- 语义校准：bge-small 512d + Qwen3-Embedding 0.6B 1024d，numpy 逻辑回归，900 条 LLM 标签；
  CV 纯语义 74.4%/76.4%；规则命中档 +0.2 后取最终分数。模型 `rubric_semantic_weights.json`。
- 规则 v1.5 主要修正：国家级主体全称 + 同句发文动作/文件词；外国央行只认正式决定；
  战事只认新升级/全球定价冲击；公司前缀、行业/地方政策、目标价、纯行情各自收紧。
- v2.0 同题重标：`labels_confirm2_v2_pass1.json`（300条）；v1.1→v2 一致72.7%，
  v2 加权分布 5星3.2%→1.2%、4星2.8%→5.2%。旧 v1.5 在 v2 标签上明显掉分
  （规则+语义 未加权62.0% / 加权71.5%）——不能把旧 v1.5 成绩当 v2 成绩。
- **旧代码状态**：v0.14.0 起 `rubric_semantic` 不再加载；`rubric_v1.py` 仅 W 不可用时 fallback。

## 复现（如需重标/重评）

```powershell
python analysis/rubric_eval/evaluate_eval.py
python analysis/rubric_eval/label_eval.py   # 需 QWEN_TOKEN_PLAN_API_KEY，会花钱
```

文件：`build_eval.py`/`label_eval.py`（抽样+标注）、`finalize_labels.py`（争议裁决）、
`evaluate_eval.py`/`evaluate_semantic.py`（指标）、`train_semantic.py`（旧语义模型）；
`labels_*.json` 为标注、`eval_*.json` 为指标、`rubric_eval_*.json` 为题目。

限制：tune1/fresh 参与调参，样本按预测等级过采样；v1.5/v2.0 已非当前标准。
更详细历史见 [rubric-review-20261215.md](../../docs/rubric-review-20261215.md)。
