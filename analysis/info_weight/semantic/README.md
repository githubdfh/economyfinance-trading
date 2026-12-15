# 信息权重 W 的自主训练实验（2026-12-15）

目的：给 W 找一个不依赖 LLM 的文本语义学生，或一个能提升人工一致率的校准模型。
**结论：没有模型达到采用标准，线上仍用 v0.2 clean prompt + 规则公式。**

## 数据

- `../weight_all300.json`：confirm2 全量 300 条输入。
- `../scores_all300_v02.json`：300 条 v0.2 LLM 教师 W（W0 126 / W1 126 / W2 37 / W3 1 / RED 10）。
- `teacher300_labels.json` / `embeddings300.npz`：展开后的教师标签与 bge+Qwen3 特征。
- `human_labels_60.json`：三批人工复核 60 条（dev20+holdout1 20+holdout2 20），仅作评估。

## 模型对比

| 方案 | 结果 | 采用 |
|---|---|---:|
| 文本语义学生（bge 512d + Qwen3 1024d；多分类逻辑回归，lam=0.001） | 5 折 CV 教师一致 **67.6%**；人工 59 条仅 **20/59**（v0.2 为 36/59） | 否 |
| v0.2 五维 + 旗标上的逻辑回归（LOOCV） | 最高约 **29/59** | 否 |
| v0.2 五维 + embedding 的岭回归（LOOCV） | 最高约 **35/59**，±1 58/59，但精确低于 v0.2 36/59 | 否 |
| 5% 步长权重网格 / 阈值搜索（全部 60 条） | 样本内最高 **37/59**（仅 +1），且不是稳定泛化收益 | 否 |
| **v0.2 clean prompt + 规则** | **36/59 非RED（37/60 含RED）；±1 57/60** | **是** |

## 复现

```powershell
python analysis/info_weight/semantic/train_semantic_weight.py
```

输出 `info_weight_semantic_weights.json`（仅留档，不接入）与 `train_semantic_report.md`。
线上 W 的调用、入库和报表对接见 `docs/information-weight-system.md` §23。

> 目录已精简：只保留最终训练/评估所需的 300 条数据与 60 条人工标签；
> 中间 teacher100 / embeddings60 / embeddings100 过程文件已移除（可由脚本重建）。
