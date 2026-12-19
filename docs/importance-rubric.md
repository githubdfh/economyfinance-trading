# 重要性 Rubric v3.0（信息权重 W 唯一主判定）

> 版本：**v3.0**（2026-12-15，已生效）
> 取代：v2.0（已归档为 `docs/importance-rubric-v2.0.md`）与 v1.1（`docs/importance-rubric-v1.1.md`）
> 适用范围：财经新闻/快讯的重要性判断、入库后筛选、分析优先级、报表排序。
> 详细规则与证据：`docs/information-weight-system.md`。

> **一句话：不再用旧的“发布者/影响范围”规则当主尺，信息权重 W 就是新的重要性。**
> W0→1星，W1→2星，W2→3星，W3→4星，W4→5星；RED 是独立红旗，不压成星级。

## 1. W 的档位与分数

`W = 100 × (0.30P + 0.15M + 0.20I + 0.25F + 0.10D) / 4`

- P 政治经济结构（30%）
- M 宏观机器/传导（15%）
- I 行业利润池（20%）
- F 企业微观/长期现金流（25%）
- D 长期耐久性（10%）
- E 证据/置信：只做硬闸门与置信，不直接乘进 W；
- K 能力圈：个人变量，不进入通用 W；个人采用参考 `W × K/4`。

### 判定顺序

1. **事实闸门**：没有新增、可验证的事实 → W0。
2. **证据/耐久闸门**：
   - E≤1 或 D≤1 → 封顶 W1；
   - 无 micro_anchor（具体到公司/行业/机制或可验证的传导）→ 封顶 W2；
   - red_flag（永久性损失/反证优先）→ **RED**，不进入星级。
3. **基础分与 W 带**：
   - W4 ≥75：重估级（长期不可逆变化，必须重估长期模型/内在价值/是否行动）；
   - W3 ≥55：模型级；
   - W2 ≥35：认知级；
   - W1 ≥15：留意；
   - W0 <15：无信息。
4. 连续分 `info_weight` 保留 0–100 原值；档位 `importance_band` 为 W0–W4 / RED / LEGACY（仅兜底）。

### W4 重估级说明（2026-12-19 核查）

- W4 不是缺失规则：沿用本页阈值 + prompt 中 P/M/I/F/D 的 4 分锚点；没有额外“重大新闻”override。
- 权重和为 1，`W≥75` 即五维加权均值≥3；无 4 分补偿时要求五项全≥3；4 分可按公式补短板。
- 真实 5688 条与 60 条人工均为 **W4=0**（最高非 RED `raw_w=61.3`）；但 v0.2 在 6 条合成极端压力
  用例中产出 3 条 W4（75.0–82.5），机制可达。当前 5 星空档是**没有合格事件**，不是代码缺失。
- 2026-12-19 的 3 个 W4 候选 prompt 均未产生 W4，且扰动 W3 评定，**全部不采用**；
  线上保持 v0.2/c846。报告见 `analysis/info_weight/w4_candidate_report.md`。

## 2. 与旧 importance 1–5 的兼容映射

`importance` 是给旧筛选/报表兼容用的整数：

| W 档 | 含义 | `importance` | 旧标签 |
|---|---|---:|---|
| W4 | 重估 | 5 | 超级 |
| W3 | 模型 | 4 | 重大 |
| W2 | 认知 | 3 | 重要 |
| W1 | 留意 | 2 | 一般 |
| W0 | 无信息 | 1 | 普通 |
| RED | 红旗（非星级） | **0（特殊）** | **红旗** |

- RED 使用 `importance=0` + `importance_band="RED"` + `info_weight_band="RED"`；
  不映射成 1–5 星，排序时单独置前，`importance_floor` / significant 过滤不把它当低星丢弃。
- `importance_reason` 由 W 档与理由生成：`W-rubric W3 → 4星：…` / `W-rubric RED 红旗：…`。
- 旧档位/规则只在 **W 关闭、缺 key、全部失败或异常** 时 fallback；
  此时 `importance_band="LEGACY"`、`importance_reason` 以 `LEGACY fallback` 开头，不冒充 W。

## 3. 运行链路

- 每个运行（批量与实时）新 canonical 资讯都会评 W：
  - 批量：抓取 + 语言过滤 + 去重后，**先**全量评 W（不再按旧 importance 截断），再映射 importance，再进行利好分析与报表；`importance_floor` 在 W 映射后生效（RED 豁免）。
  - 实时：单条在入库前评 W；W 不可用则回退旧规则。
- 结果写回同一资讯：`info_weight`、`info_weight_band`、`info_weight_reason`、`importance`、`importance_band`、`importance_reason`；
  SQLite/JSONL/Excel（raw、processed、JSONL 转换）同步。
- 同一内容按 `title+content[:500]` 缓存复用 W，避免重跑重新计费。
- Excel 排序：**RED 单独置前** → `importance` 降序 → `info_weight` 降序 → 发布时间降序。
- 旧 `importance_rubric.semantic` 不再加载；`utils/rubric_v1.py` 只作为 fallback。

## 4. 当前证据与限制

- 60条人工复核（3批）：v0.2 W 完全一致 **37/60=61.7%**、±1档 **57/60=95%**；
  v0.3/v0.4 prompt 候选均未在未见 holdout 上优于 v0.2，未采用。
- 300条教师 W 上训练的 bge+Qwen3 语义学生：5折CV教师一致 67.6%，但人工仅 20/59（v0.2 36/59）→
  **未采用**；线上 W 仍由 qwen4-max 按 v0.2 prompt 打分。
- 尚未有行情结果验证/多评审一致；W4 在 60 条人工样本中未出现。
  这些限制不阻碍 W 作为目前唯一标准，但**不能把 W 分数当直接买卖信号**。

## 5. 版本管理

- v3.0 与 `v0.14.0` 一同发布；v2.0 标准文本归档 `importance-rubric-v2.0.md`，v1.1 归档 `importance-rubric-v1.1.md`。
- 旧 v2.0 的“影响范围优先”仅保留为历史标准/fallback 依据；当前新资讯的重要性由 W 决定。
