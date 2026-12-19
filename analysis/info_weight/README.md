# 信息权重 W 打样与验证（2026-12-15）

**当前结论：W 是重要性 Rubric v3.0 的唯一主判定**（W0→1…W4→5；RED 单列）。
线上 W 使用 qwen4-max + v0.2 规则；评分 prompt 冻结在
`prompts/information_weight_v0.2.md`（SHA `c8461f29934f61f1`）。
设计/实验结论见 [docs/information-weight-system.md](../../docs/information-weight-system.md)。

## 关键数据与产物

| 类别 | 文件 |
|---|---|
| 人工复核 60 条（3 批：dev/holdout/holdout2） | `review_pack_20_reviewed.xlsx`、`holdout_review_20_reviewed.xlsx`、`holdout2_review_20_reviewed.xlsx`；合并 `semantic/human_labels_60.json` |
| 人工 40 条（前两批） | `human_labels_40.json`、`human_input_40.json`；v0.2 评分见 `scores_pilot_v02_clean_independent.json` + `scores_holdout20_v02.json` |
| 评分记录 | `scores_pilot_v02_clean_independent.json`（c846）、`scores_holdout20_v02.json`、`scores_holdout2_20_v02.json` |
| 候选记录（未采用） | `scores_pilot_v03_candidate.json`、`scores_holdout20_v03.json`、`scores_human40_v04.json`、`scores_holdout2_20_v04.json` |
| 全量 300 教师 W | `weight_all300.json` → `scores_all300_v02.json` → `semantic/teacher300_labels.json` |
| 语义学生 | `semantic/train_semantic_weight.py`、`info_weight_semantic_weights.json`（留档不接入）、`train_semantic_report.md` |
| 摘要报告 | `review_summary.md`、`holdout_summary.md`、`holdout2_summary.md`、`error_analysis_40.md`、`v03_candidate_report.md`、`v04_candidate_report.md`、`breadth_level_probe_report.md` |
| 数据/脚本 | `build_pilot.py`、`build_labels_40.py`、`build_holdout*.py`、`breadth_probe.py`、`score_weight.py`、`analyze_*.py`、`review_pack_20.md/.csv` |
| W4 核查（2026-12-19） | `prompt_v05*_w4_addendum.txt`、`weight_*_w4*.json`、`scores_*w4*.json`、`w4_candidate_report.md`；结论：v0.2可产出W4（合成压力），真实样本0；候选未采用 |

## 验证结论（速览）

- 60 条人工：v0.2 完全一致 **37/60=61.7%**、±1档 **57/60=95%**；W0–W3 分布基本覆盖，W4 未出现。
- v0.3 只改 prompt 锚点：dev 18/20，但 unseen holdout **10/20 vs v0.2 13/20 → 废弃**。
- v0.4 加入“影响广度+决策层级”：40 条 28/40（平）、±1 40/40；holdout2 **9/20（与 v0.2 平）→ 废弃**。
- 300 教师 W 的语义学生：5折CV教师一致 67.6%，人工 **20/59**（v0.2 36/59）→ 否决；
  calibrator/权重/阈值搜索最高约 37/59，无稳定提升。**保持 v0.2**。

## 已知限制

单评审、n=60、带级精确度仍不稳（W2/W3 边界）；无行情验证；语义学生未过门槛；
W4 在样本中未出现。因此 W 是重要性主判定，但**不是直接买卖信号**。

## 复现

```powershell
python analysis/info_weight/semantic/train_semantic_weight.py
python analysis/info_weight/score_weight.py --in analysis/info_weight/weight_pilot_60.json \
  --out analysis/info_weight/scores_pilot_v02_clean_independent.json
```

`score_weight.py` 依赖冻结 prompt c846；重评需 `QWEN_TOKEN_PLAN_API_KEY`，其余历史产物默认无需重跑。
`semantic/` 保留最终 300 教师/60 人工数据与训练脚本；中间 `teacher100/embeddings60/100` 已精简。
