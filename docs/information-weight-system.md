# 信息权重 W 与重要性 Rubric v3.0

> **当前状态（2026-12-15，v0.14.0 起）**：**W 就是 `importance` 的唯一主判定**：
> W0→1星、W1→2星、W2→3星、W3→4星、W4→5星；RED 为独立红旗（`importance=0`，单列置前）。
> 当前标准：[importance-rubric.md](importance-rubric.md)；历史 v2.0：[importance-rubric-v2.0.md](importance-rubric-v2.0.md)。
> **W 评分 prompt 冻结在 `prompts/information_weight_v0.2.md`（SHA `c8461f29934f61f1`）**，
> 本文不再是 prompt 来源，可自由精简。

## 1. W 是什么

> 信息权重 = 一条新增、可验证的事实，经过政治经济结构 → 宏观机器 → 行业利润池 →
> 企业微观基础 → 长期内在价值，还能剩余多少“更新 3–10 年判断”的证据力。

它不是热度、不是涨跌预测，也不是仓位。灵感来自巴菲特（所有权/护城河/所有者盈余）、
芒格（反证/生存/机会成本）、林奇（单位经济/成长故事）、达利欧（经济机器/可信度加权），
主干是政治经济学（规则/产权/准入/税负/补贴/监管/利益分配）。

## 2. 公式与字段

`W = 100 × (0.30P + 0.15M + 0.20I + 0.25F + 0.10D) / 4`

| 维度 | 权重 | 问什么 |
|---|---:|---|
| **P** 政治经济结构 | 30% | 改变了谁的规则/权利/成本/收益分配？ |
| **M** 宏观机器 | 15% | 经过哪个宏观变量/政策反应函数传到资产？ |
| **I** 行业利润池 | 20% | 供需/价格/准入/议价权/集中度怎样变？ |
| **F** 企业微观基础 | 25% | 收入、毛利、CAPEX、ROIC、现金流、治理是否变？ |
| **D** 耐久 | 10% | 一次性 / <1年 / 1–3年 / >3年 / 永久（0–4） |

- 每维 0–4 分；`E` 证据（0–4）只做闸门/置信，不直接乘进 W；
- `K` 能力圈（0–4）是个人变量，**不进入通用 W**；个人参考 `personal_fit_k = W×K/4`；
- 连续分保留 0–100；档位 W0–W4（阈值 15/35/55/75），RED 单列。

## 3. 硬闸门（先于加权）

1. `has_new_fact=false` → **W0**（旧闻、复述、纯行情、传闻、一般表态）。
2. `E≤1` 或 `D≤1` → 封顶 **W1**；无 `micro_anchor`（指不出价格/量/成本/规则变量）→ 封顶 **W2**。
3. `red_flag=true`（杠杆/流动性危机、造假/审计、实控人诚信、退市/永久损失、不可逆制裁/国有化等）
   → **RED**，不进入星级排序，红旗单列置前；`importance_floor`/significant 过滤豁免。
4. 其余按基础分入档：`W4≥75` 重估级、`W3≥55` 模型级、`W2≥35` 认知级、`W1≥15` 留意、`W0<15` 无信息。

`importance` 映射：W0→1 / W1→2 / W2→3 / W3→4 / W4→5；RED→0（特殊）。`importance_band` 保留原档。

## 4. 运行与存储

- **批量 run**：抓取、语言过滤、去重后，对全部新 canonical 评 W（不按旧 importance 或上限截断），
  再映射 importance；然后利好分析、Excel/JSONL 输出。**实时模式**入库前逐条评 W。
- W 不可用（关闭/缺 key/全部失败）→ 旧 `type5-v1.5` 规则 fallback，`importance_band="LEGACY"`；
  旧语义校准不再加载。
- 运行保护：W 默认 `max_retries:0`、单请求 `timeout:90`；首批 429/配额耗尽或超时/断连
  即中止剩余批次（其他异常累计 `max_failures:3` 中止）。每成功一批就地追加
  `weights_YYYYMMDD.jsonl` 并挂回缓存，每 10 批打进度；余下回退 `LEGACY`。
  W 提前中止时 scheduler 跳过本轮利好分析，避免同一端点/配额再刷 76 批。
- 字段：`info_weight`（0–100）、`info_weight_band`、`info_weight_reason`、`importance`、
  `importance_reason`、`importance_band`；写回 SQLite、JSONL、Excel。
- 结果缓存：`title+content[:500]` 复用，路径 `output/information_weight/weights_YYYYMMDD.jsonl`
  （每行含 raw_w/band/why）。排序：RED 置前 → importance → info_weight → publish_time。

## 5. 验证与选型

| 评估 | 结果 |
|---|---|
| 人工复核 3 批共 60 条（dev20+holdout1 20+holdout2 20） | v0.2 完全一致 **37/60=61.7%**，±1档 **57/60=95%**；W4 未出现 |
| v0.3 prompt 候选（改锚点） | dev 15→18/20；unseen holdout 10/20 vs v0.2 13/20 → **否决** |
| v0.4 prompt 候选（影响广度+决策层级） | 40条精确28/40（平）、±1 40/40；holdout2 9/20（平）→ **否决** |
| B/L 单独探测 | 与人工 W 的 Spearman .36/.55；`B≥3,L≥3` 仍有 W3/W2/W1/W0 → 不足以定档 |
| 300 条 v0.2 教师标签训练语义学生（bge+Qwen3） | 5折CV教师67.6%，人工仅20/59（v0.2 36/59）→ **未采用** |
| 五维calibrator/权重网格/阈值搜索 | 最高约37/59，无稳定泛化提升 → **不采用** |

**结论：线上 W 仍用 qwen4-max + v0.2 规则（prompt 冻结 SHA `c8461f29934f61f1`）。**
人工 60 条里 W2/W3 边界仍不稳；无行情结果/多评审 gold，不能当买卖信号。

## 6. 文件与复现

- 人工标签/评分：`analysis/info_weight/human_labels_40.json`、`holdout2_results.json`、
  `review_results.json`、`scores_pilot_v02_clean_independent.json`。
- 300 教师：`weight_all300.json` → `scores_all300_v02.json` → `semantic/teacher300_labels.json`。
- 可复现：`python analysis/info_weight/semantic/train_semantic_weight.py`；
  `python analysis/info_weight/score_weight.py --in ... --out ...`（需 Key）。
- 详细历史报告：`analysis/info_weight/{review_summary,holdout_summary,holdout2_summary,error_analysis_40,v03_candidate_report,v04_candidate_report}.md`。

### 2026-12-19 分批回填

- `scripts/backfill_w_rubric.py`：按旧重要性降序、每 100 条一提交（JSONL 原子写先、SQLite 后），
  可重跑续上；5680 条 LEGACY 已全部补 W（5650 条批量通过；剩余 5 条被批量内容审核拦截，
  单条重试全部通过）。最终：`RED 210 / W0 2945 / W1 2163 / W2 347 / W3 23 / W4 0`，
  `LEGACY=0`、`待信息权重=0`；JSONL 与 DB 各档一致；12-16～19 报表已重生成。

### W4 核查（2026-12-19）

- 5688 条真实 W/RED + 60 条人工中 W4=0；维度分布 P/M/I/E 无 4 分，F=4 仅 5 条（均 RED），
  D=4 仅 3 条，五项全≥3 的条目 0 条 → 因此自然未触发 `W≥75`。
- 基线 v0.2 在 6 条合成极端压力用例上产出 3 条 W4（75.0–82.5），W4 路径可达；
  3 个补 W4 提示候选（v0.5/v0.5b/v0.5c）均未产生 W4 且使当前 W3 探针大量降档 → 均不采用。
- 线上 v0.2/c846 不变，W4 保留为极稀有的“制度/宏观/行业秩序不可逆”重估档；详见
  `analysis/info_weight/w4_candidate_report.md`。

> 历史：v0.12.19 时 W 只做数据对接/次级排序；v0.14.0 起成为唯一主判定；
> 旧 v0.12.19 详细设计稿可在 git `v0.14.1`/更早的 `CHANGELOG.md` 与 `docs/information-weight-system.md` 查阅。
