# analysis/ — 离线评测与实验

> 线上只使用本地 embedding/规则；LLM 只用于离线标注与评测，不在去重中调用。
> 当前重要性标准为 [Rubric v3.0](../docs/importance-rubric.md)；本目录包含其历史与 W 证据。

## 去重评测

| 文件 | 日期 | pair 数 | LLM Y/N |
|---|---:|---:|---|
| `dedupe_pairs_1214_feats.json` | 2026-12-14 | 184 | 158 / 26 |
| `dedupe_pairs_1208_feats.json` | 2026-12-08 | 152 | 100 / 52 |

- 336 对：`qwen4-max` 判“是否同一件事”；特征含 cos/esim/tj/g4/cj/lcs/lenr/same_src/num_ov。
- 词面（双阈值+同源/4-gram）P/R/F1 ≈ .933/.868/.900；**+ bge embedding .82 → .922/.922/.922**；
  Qwen3-Embedding .82 → P .927/R .938/F1 .933（30x 慢，可选）；reranker 无提升、不采用。
- 复跑/特征生成见 `analysis/dedupe_pairs_*.json` 与 CHANGELOG v0.12.10–v0.12.17。

## 重要性 Rubric

- [rubric_eval/README.md](rubric_eval/README.md)：四套各 300 条评测、v1.5/语义/ v2.0 重标（**历史**）。
- [info_weight/README.md](info_weight/README.md)：W v0.2 人工复核 60 条、v0.3/v0.4 候选否决、
  300 条教师 W 与语义学生实验（**当前 W 的依据**）。

## 当前标准

- `docs/importance-rubric.md`：**v3.0（W 唯一主判定；W0→1…W4→5；RED 单列）**
- `docs/importance-rubric-v2.0.md`、`docs/importance-rubric-v1.1.md`：归档
- `info_weight/semantic/`：训练/评估脚本与报告（语义学生留档，不接入）
