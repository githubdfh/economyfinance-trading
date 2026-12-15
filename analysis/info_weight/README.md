# 信息权重体系打样与验证（2026-12-15）

设计文档：`docs/information-weight-system.md`（v0.2 → **Rubric v3.0：W 是 importance 唯一主判定**，W0→1…W4→5；RED 单列；旧 v2.0/v1.5 仅 fallback）。

## 文件

| 文件 | 用途 |
|---|---|
| `weight_pilot_60.json` | 从 confirm2 的 300 条 v2.0 标签里，每级 12 条分层抽 60 条（seed 20261215） |
| `build_pilot.py` | 复现该 60 条分层抽样 |
| `score_weight.py` | qwen4-max 离线打样；依赖 `utils/information_weight.py` 的共享 prompt/解析/公式 |
| `scores_pilot_v01.json` | v0.1 原公式（E×K 双乘数问题），历史 |
| `scores_pilot_v02.json` / `_pass2.json` | v0.2 首轮（**含示例泄漏，仅作开发记录**） |
| `scores_pilot_v02_clean.json` / `_clean_repeat.json` | 去掉示例后的正式清洁 prompt；同 prompt 两次 |
| `scores_pilot_v02_clean_independent.json` | 再补“每条独立，不参考同批”指令后的最新一轮 |
| `prompt_v03_addendum.txt` | v0.3 候选锚点（只改 A 新闻主体/B 中央战略/C 官方回应；不改权重/阈值） |
| `scores_pilot_v03_candidate.json` | v0.3 候选在 60 条 clean pilot 上的评分；**未上线** |
| `v03_candidate_report.md` | v0.3 对照：人工一致率、改带清单、残差与漂移 |
| `weight_holdout_20.json` / `build_holdout.py` | 从 confirm2 未入60的240条抽的新 holdout（v2=4:10,3:5,2:3,1:2，seed 20261219） |
| `scores_holdout20_v02.json` / `_v03.json` | v0.2、v0.3 对 holdout 的独立评分 |
| `holdout_review_20.xlsx` / `build_holdout_review.py` | 空白 holdout 盲评模板（先给W，再看模型对照） |
| `holdout_review_20_reviewed.xlsx` | 用户已完成的盲评（20/20）；2026-12-15 |
| `holdout_summary.md` / `holdout_results.json` / `analyze_holdout.py` | holdout 对比：v0.3 被否决 |
| `human_labels_40.json` / `build_labels_40.py` | dev20+holdout20 合并的人工 W 标签（含备注/维度） |
| `error_analysis_40.md` | 40条误差分析：12条不一致、权重/阈值天花板、待澄清的W3规则 |
| `human_input_40.json` | 40条人工标签对应的原始输入（v0.4 对照用） |
| `prompt_v04_addendum.txt` / `scores_human40_v04.json` | v0.4 候选锚点（影响广度+决策层级）及40条评分 |
| `v04_candidate_report.md` | v0.4 对照：修5错5、精确28/40持平、±1 40/40 |
| `breadth_probe.py` / `breadth_level_40.json` / `breadth_level_probe_report.md` | 单独探测 B影响广度/L决策层级（与人工W的Spearman .36/.55；不够定档） |
| `weight_holdout2_20.json` / `build_holdout2.py` | 第二批未见 holdout（排除pilot60+holdout1；v2=4:10,3:5,2:3,1:2，seed 20261220） |
| `scores_holdout2_20_v02.json` / `_v04.json` | v0.2、v0.4 对第二批 holdout 的评分 |
| `holdout2_review_20.xlsx` / `build_holdout2_review.py` | 空白 holdout2 盲评模板（先给W，再看模型对照） |
| `holdout2_review_20_reviewed.xlsx` | 用户已完成的 holdout2 盲评（20/20） |
| `holdout2_summary.md` / `holdout2_results.json` / `analyze_holdout2.py` | holdout2 结果：v0.4未优于v0.2 |
| `report_pilot.py` | 复算分布、v2 交叉表、Spearman、一致性和权重敏感性 |
| `review_pack_20.xlsx` | **空白复核模板**（换行/列宽/行高/下拉/冻结）；全部 W2/W3 + 4条W1 +4条W0 |
| `review_pack_20_reviewed.xlsx` | 用户已填的复核表（20/20，已补 R291）；2026-12-15 |
| `review_summary.md` / `review_results.json` | 复核一致率、5条分歧、信号与下一步 |
| `analyze_review.py` | 从已填复核表复算汇总 |
| `review_pack_20.csv` / `.md` | 同一份数据的机器版 / 卡片式阅读版 |
| `build_review_pack.py` | 从 pilot 与 clean_independent 分数重建 xlsx/csv/md 复核包 |
| `weight_all300.json` / `scores_all300_v02.json` | confirm2 全量300条 v0.2 教师W标签（W0 126/W1 126/W2 37/W3 1/RED 10） |
| `semantic/` | 语义学生训练/评估产物：`train_semantic_weight.py`、`info_weight_semantic_weights.json`、`train_semantic_report.md` |
| `holdout2_review_20_reviewed.xlsx` / `holdout2_summary.md` | 第二批 unseen holdout 人工复核：v0.4未优于v0.2 |

模型：qwen4-max，config.yaml 的 token-plan endpoint，temperature=0（pass2 曾用 0.3）。
每个 score JSON 的 meta 都有 `prompt_sha`、usage、成本；没有给模型看 v2 标签或旧评分。

## 已发现并修正的两个验证问题（重要）

1. **示例泄漏**：v0.2 首轮的评分 prompt 是整份文档，其中 §11 的 5 个示例里有
   **4 个（R112/R088/R068/R160）被抽进 60 条验证样本**。这会把答案分数带给模型。
   已修：`utils.information_weight.build_system_prompt()` 只取 §0–§10，§11 及以后不进 prompt；
   `test_information_weight.py` 断言 prompt 不含 R068/R088/R160/R299/`## 11.`。
   因此本文中 §12/§13 的旧数字是**预清洗开发数据**，不再是验收数字。
2. **同批串扰**：模型在 batch 内会说“与第 1 条同一加息决议”→把 R167 判成 W0。
   已修：评分 prompt 加第 7 条：每条独立，禁止引用其他编号或把相似标题当重复。
   修复后 R167 恢复成 W2（与 R160/R162 一致）；但数据仍证明单遍分数有噪声。

## 清洗后的结果（clean prompt，不含示例）

**去示例但尚未加独立性条款**（`scores_pilot_v02_clean.json`，prompt_sha `f1ddea6f594fd164`）：
W0 17 / W1 34 / W2 8 / W3 1 / W4 0；Spearman(v2)=0.55。
同 prompt 再跑一遍（`_clean_repeat`）：W0 16 / W1 33 / W2 10 / W3 1；
**W 带一致 55/60=91.7%，Spearman=0.97**，top10 重叠 7/10，`has_new_fact` 一致 58/60。

**加入独立性条款后的最新一轮**（`scores_pilot_v02_clean_independent.json`，
prompt_sha `c8461f29934f61f1`）：**W0 12 / W1 36 / W2 11 / W3 1 / W4 0**，
Spearman(v2)=0.66；与上一版清洁结果相比 W 带 51/60 一致、Spearman=0.88。
**单遍 W 带仍会跳动 9/60 条，因此不能把 W 带当硬证据；接入前应多次评分取平均/中位，或只用连续 W + 人工复核。**

| 清洗后（连续 W） | 分数 |
|---|---:|
| v2 importance vs W 的 Spearman | 0.55–0.66（两次清洁 prompt） |
| 同 prompt 重复的 W 相关性 | 0.97（去示例版）；0.88（加独立性前后） |
| W=W3 的唯一持续项 | R299 消费税征收环节/税率调整（61.3） |
| W4 | 0 |

## v0.1 → v0.2 的规则修订（已固定）

- v0.1 用 `W=基础分×(E/4)×(K/4)`；60 条上 W0 54 / W1 6，最大 28.8。
  根因：**K（能力圈）是投资者的个人变量，不是信息属性**，且 E×K 双乘数≈0.23 把分数抹平。
- v0.2：`W=基础分`，E 只做证据闸门/置信备注，K 单独 `personal_fit_k`，
  个人采用 = W×(K/4)。同时把“消息面上引用昨日公告/别人已发布政策不是本条新事实”
  写入 prompt。
- 权重敏感性（clean_independent 基础分）：`价值F重`/`宏观P重`/`等权`/`P略重`
  Spearman .92–.99，但 top10 重叠仅 5–9；权重选择会改变边缘排序，不是“无关紧要”。

## 尚未做 / 接入状态

- **用户人工复核回收 20/20**：完全一致 15/20=75.0%，±1档内 19/20=95.0%，
  二次加权 kappa .767；5条不同意（4条用户上调、1条下调）。仅一位复核人、n=20，
  不是独立多评审 gold；仍无第二模型/行情结果验证。详见 `review_summary.md`。
- **v0.3 prompt-only 候选已跑**（`prompt_v03_addendum.txt`）：dev 20 条完全一致
  15/20→**18/20**，±1 档内 19/20→**20/20**；60 条 W0 13/W1 31/W2 13/W3 3，
  11/60 改带；残余 2 条是 R230（W2 vs 用户 W3）和 R162（W0 vs 用户 W1）。
  **但 unseen holdout 20 条盲评把它否决**：v0.2 完全一致 13/20=65%、
  v0.3 10/20=50%；±1 档均 20/20（二次加权 kappa .764 vs .629）。v0.3 在
  holdout 只改了3条带（R133/R289/R270）且**全部改错**，修复 dev 分歧 0/7。
  **决定：废弃 v0.3，不切 shadow/生产；保持 v0.2。** 详见 `holdout_summary.md`。
- `utils/information_weight.py` 已抽出共享核心（prompt/解析/公式/闸门），8 个 core
  单测通过；`utils/information_weight_shadow.py`（类名沿用旧名，现为 Rubric 评分器）+
  scheduler 已接入 **Rubric v3.0**（本地与 example 均 `enabled: true`, min/max=0）。
  4 个评分器单测 + 5 个字段/存储/Excel 对接单测 + 映射/scheduler/W-fallback 测试通过；
  **总计 99 tests OK**。跨运行缓存 `use_cache: true` 按 `title+content[:500]` 复用。
  W 写 `output/information_weight/weights_YYYYMMDD.jsonl`，并挂到同一 `NewsItem` /
  SQLite / JSONL / Excel；**W 即 importance 主判定**（W0→1…W4→5，RED 单列置前）。
  W 不可用/失败时旧规则 fallback（`importance_band=LEGACY`），不阻断主流程。
- v0.2 两次人工复核（dev 15/20、holdout 13/20）合计 28/40=70%，±1 档 39/40；
  **W带精确一致仍不稳，只能 shadow 参考**。不再据这20条 holdout 调参；若继续，
  需另取新样本并重新检验。
- **40条误差分析**：12条不一致中10条模型判低、2条判高；模型 W2 16 vs用户12、
  W3 1 vs用户6。权重5%网格和阈值搜索的样本内精确率都超不过28/40；同维度
  R133/R187 用户给W2/W3、同维度 R192/R140 用户W3/W2 → 是语义/类别缺口，不是权重。
  详见 `error_analysis_40.md`。
- **用户澄清了 W3 两把尺**：影响广度（R187社保/养老千家万户 > R133仅保荐人）+
  决策层级（中央经济工作会议是指导旗帜 > 外汇局是调控执行）。据此做 v0.4：
  40条**精确仍 28/40**、±1提升到 40/40；修对 R068/R192/R096/R187/R193，
  改错 R088/R113/R161/R133/R289。分布更接近用户（W3 4 vs1，用户6）但精确没赢。
**v0.4 不采用，shadow 仍 v0.2。** 详见 `v04_candidate_report.md`；
**第二批 unseen holdout 20 条（用户盲评）已验证**：v0.2 精确 9/20=45%、
v0.4 9/20=45%（±1：18/20 vs 19/20；quadratic kappa .361 vs .500）。
v0.4 改5条、修2条(R155,R277)、错2条(R128,R196)、另1条缩距未修正(R173)；精确
率持平，**未达到“优于 v0.2”的门槛，最终保持 shadow v0.2**。三次复核合计60条：
v0.2/v0.4 精确均37/60=61.7%，±1 57/60 vs 59/60。详见 `holdout2_summary.md`。
- **B/L 单独探测**：影响广度B与人工W的Spearman .36，决策层级L .55；
  `B≥3,L≥3` 的10条里仍混有W3/W2/W1/W0（5/3/1/1），R088与R230的B/L相同却
  用户W2/W3 → 两把尺是必要线索而非充分规则，不能简单加进线性公式。
  详见 `breadth_level_probe_report.md`。
- **自主训练/寻优（2026-12-15）**：300条教师W上训练 bge+Qwen3 语义学生，5折CV教师
  一致67.6%，但人工59条仅20/59（v0.2 36/59）→ 否决；五维calibrator、权重网格、阈值
  搜索最高也只到约37/59，无稳定提升。**结论：线上W仍用v0.2 clean prompt+规则；训练
  产物留档在 `semantic/`。**
- **importance 主判定切换（Rubric v3.0）**：`NewsItem` 新增 `importance_band` 与
  `info_weight/info_weight_band/info_weight_reason`；批量 run 先去重、再全量评 W、再映射
  `importance`，实时模式入库前逐条评 W；SQLite/JSONL/Excel 同步；排序 RED 单独置前 →
  `importance` → `info_weight` → 时间。详见设计文档 §23 与 `docs/importance-rubric.md`。

## 复现

```powershell
python analysis/info_weight/build_pilot.py
python analysis/info_weight/score_weight.py --in analysis/info_weight/weight_pilot_60.json \
  --out analysis/info_weight/scores_pilot_v02_clean_independent.json
python analysis/info_weight/score_weight.py --in analysis/info_weight/weight_pilot_60.json \
  --out analysis/info_weight/scores_pilot_v03_candidate.json \
  --addendum analysis/info_weight/prompt_v03_addendum.txt --rubric-version v0.3-candidate
python analysis/info_weight/report_pilot.py
```
