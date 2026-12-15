# 去重评测集（LLM 离线标注）

仅用于**离线调参/回测**，线上 `DedupEngine` 不调用 LLM。

| 文件 | 日期 | pair 数 | LLM 标注 Y / N |
|---|---|---|---|
| `dedupe_pairs_1214_feats.json` | 2026-12-14 | 184 | 158 / 26 |
| `dedupe_pairs_1208_feats.json` | 2026-12-08 | 152 | 100 / 52 |

## 字段

- `cos`：topic 层的全文 TF-IDF 余弦
- `c_*` = canonical（先被登记的那条），`d_*` = duplicate（被匹配的那条）
- `llm_label`：qwen4-max 判「两条是否同一事件（同一新闻事实）」，只有 Y / N
- `tj`：标题 bigram Jaccard；`title_tok`：双方标题共享的英文词
- `lcs_title` / `lcs_full`：标题 / 全文最长公共子串长度（归一化后）
- `g4`：4-gram 重叠系数（|Qa∩Qb| / min(|Qa|,|Qb|)）
- `cj`：正文 bigram Jaccard；`lenr`：长度比；`same_src`：是否同源；`num_ov`：数字重叠
- `esim`：本地 embedding（BAAI/bge-small-zh-v1.5）余弦相似度

## 生成方式

1. 取当天 DB 记录 + 前一天 48h 做 seed（fuzzy 关），按 `len(content)+len(title)` 降序跑 `DedupEngine`
2. 收集所有「topic 层命中」的 pair（`last_topic_cos > 0`）
3. 用 qwen4-max 标注 Y/N（提示词：「判断两条资讯是否在报道同一件事；只涉及同一公司/行业/话题不算」）
4. 抽特征

## 已知局限

- LLM 标注本身有噪声（如「伊朗击落美军 MQ-9」两条被标 N）
- 只有两天、336 对，阈值是在这上面调的，可能有轻微过拟合

## embedding 评测（v0.12.15）

在 engine 级（`DedupEngine(embedder=EmbeddingStore())`）对同样的 336 对：

| 规则 | 精度 | 召回 |
|---|---|---|
| 词面（双阈值 + 同源/4-gram 闸门） | .940 | .853 |
| + embedding ≥ 0.82 | .939 | .895 |
| + embedding ≥ 0.80 | .932 | .899 |
| + embedding ≥ 0.76 | .908 | .922 |

## cross-encoder reranker 评测（v0.12.16）— 未采用

`BAAI/bge-reranker-v2-m3-int8`（fastembed `TextCrossEncoder`，ONNX int8，570MB）
对 336 对逐对打分（正向 + 反向都跑，`rerank` / `rerank_rev` 字段），结果**没有超过**
「词面 + embedding」的 base 规则：

| 规则 | 精度 | 召回 |
|---|---|---|
| rerank ≥ 0 | .795 | .915 |
| rerank ≥ 2 | .836 | .752 |
| 双向 max ≥ 2 | .815 | .953 |
| base（lex + esim ≥ .82） | **.922** | **.922** |
| base AND rerank ≥ -2 | .924 | .899 |
| base OR rerank ≥ 4 | .890 | .942 |

→ 不接入生产（多 570MB 模型 + 每组 ~150ms，换不来精度）。

## Qwen3-Embedding-0.6B 评测（v0.12.17）

`Qwen/Qwen3-Embedding-0.6B-Q`（ONNX int8，1024 维，1.12GB，取自 ModelScope
`Qdrant/Qwen3-Embedding-0.6B-onnx`）在 336 对上的余弦（`esim_qwen` 字段，
见 `dedupe_pairs_qwen_emb.json`）：

| 阈值 | 精度 | 召回 |
|---|---|---|
| qwen ≥ .76 | .924 | .942 |
| qwen ≥ .78 | .944 | .915 |
| qwen ≥ .80 | .955 | .895 |
| qwen ≥ .82 | .961 | .868 |

组合：`lex OR qwen>=.82` → **P .927 / R .938 / F1 .933**
（当前默认 `lex OR bge>=.82` → P .922 / R .922 / F1 .922）。

代价：563 条文本 228.5s（0.41s/条）vs bge-small-zh 7.2s（13ms/条）≈ 30x。
→ 默认仍用 bge-small-zh；Qwen 作为可选升级（`embedding.model` + `embedding.model_path`）。

## 重要性 Rubric 离线评测

见 [`rubric_eval/README.md`](rubric_eval/README.md)（四套各 300 条、qwen4-max 标注；
确认集 `type5-v1.5` 未加权 61.0% / 70% 级历史结果；v2.0 同题重标见
`labels_confirm2_v2_pass1.json`）。这些是 v1.1/v2.0 历史评测，**不是当前 v3.0/W 成绩**。

## 信息权重 W 与当前 Rubric v3.0

- [`info_weight/README.md`](info_weight/README.md)：W v0.2 规则、60 条人工复核（3 批）、
  v0.3/v0.4 候选否决、300 条教师标签、语义学生训练实验；以及 W 接入 importance 的说明。
- 当前标准：`docs/importance-rubric.md` **v3.0（W 唯一主判定）**；
  W0→1…W4→5，RED 单独置前；v2.0 归档 `docs/importance-rubric-v2.0.md`。
- 关键数据：`info_weight/human_labels_40.json`、`holdout2_results.json`、
  `scores_all300_v02.json`、`semantic/`（训练/trace）。
