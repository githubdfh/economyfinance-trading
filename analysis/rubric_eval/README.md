# 重要性 Rubric 离线评测（2026-12-15）

> 仅离线评测；线上 `utils/rubric_v1.py` 仍不调用 LLM。
> 数据来自 `data/news.db`（2026-12-01 之后），并排除 `annotation/` 里 40 条已有 URL。

> **2026-12-15 晚：当前标准已是 Rubric v3.0（信息权重 W 唯一主判定）。**
> 本页 v1.5 的全部数字与 v2.0 重标都是历史评测，不是 v3.0/W 成绩；v2.0 决策见
> `docs/rubric-review-20261215.md`，现行标准见 `docs/importance-rubric.md`（v3.0）。
> v1.5 规则仅作 W 不可用时的 fallback；v2.0 归档 `docs/importance-rubric-v2.0.md`。

## 数据集（四套，互不相交，各 300 条）

| 文件 | seed | 用途 | 标注 |
|---|---:|---|---|
| `rubric_eval_1215.json` + `labels_final.json` | 20261215 | 调参集 1 | qwen4-max 三遍，含 17 条争议裁决 |
| `rubric_eval_fresh_1215.json` + `labels_fresh_pass1.json` | 20261216 | 调参集 2 | qwen4-max 单遍 |
| `rubric_eval_confirm_1215.json` + `labels_confirm_pass1.json` | 20261217 | 阶段确认（规则；后也用于语义方案比较） | qwen4-max 单遍 |
| `rubric_eval_confirm2_1215.json` + `labels_confirm2_pass1.json` | 20261218 | **最终盲测（方案冻结后唯一一次）** | qwen4-max 单遍 |

- 抽样：按当时 `rubric_v1` 的预测等级分层，固定配额 L1=80 / L2=70 / L3=70 / L4=45 / L5=35；
  universe 为 20,594 → 20,294 → 19,994 → 19,694 条（逐套排除前面的评测集 `db_id`）。
- `content` 取正文前 500 字，与 `rubric_v1.classify` 的窗口一致。
- 第一条集里的 `split` (dev/holdout) 在调参中也先后被使用，**不能当独立 holdout**。
- 标注输入只有标题+正文，不给模型看自动等级。system prompt 内嵌
  `docs/importance-rubric.md` 全文（`label_eval.py`，model=qwen4-max，`prompt_sha=689e560b6a0ee9ed`）。
- 第一套的 pass1/pass2 完全一致 283/300（94.3%）；17 条争议用 pass3 取多数（16 条，
  另有 1 条三方各异取 pass1）。fresh/confirm 只跑了一遍，没有二次裁决。
- 多轮调用的估算成本合计约 **¥13.8**（按 config 的 qwen4-max 单价）。

## 主要指标

`未加权` = 300 条样本上的准确率；样本是**按预测等级过采样**的，不能直接当总体准确率。
`加权` = 每层按 `N_h / n_h` 反加权，才是对 12 月全库分布的估计。
基线为改动前 `rubric_v1`（type5-v1.4），新算法为 type5-v1.5。

| 数据集 | 用途 | v1.4 未加权 | v1.4 加权 | v1.5 未加权 | v1.5 加权 |
|---|---|---:|---:|---:|---:|
| tune1 (300) | 调参 1 | 49.7% | 60.0% | 93.0% | 92.9% |
| fresh (300) | 调参 2 | 58.3% | 61.0% | 65.0% | 64.7% |
| confirm (300) | 阶段确认（规则） | 53.3% | 57.5% | 61.0% | 69.2% |
| **confirm2 (300)** | **最终盲测** | **55.7%** | **62.6%** | **62.7%** | **67.9%** |

**结论要写粗体：tune1 的 93% 是样本内成绩（它和 fresh 都已被用于改规则），不能对外宣称。**
规则 v1.5 的最终盲测是 confirm2：**未加权 62.7% / 加权 67.9%**
（v1.4 基线 55.7% / 62.6%）。打开语义校准后 confirm2 为 **76.0% / 81.6%**
（相对规则 +13.3 / +13.7pt，相对基线 +20.3 / +19.0pt）。
阶段 confirm 的未加权 61.0%、±1 星率 80.7%，按层分 P/R/F1 如下（用来看错误形态）：

> 注：confirm 在规则 v1.5 阶段未参与改规则，但后来比较语义方案时读了它的分数；
> confirm2 在方案冻结后才建，没用于任何选型，是本次最终盲测。

| 真实等级 | 支持 | P | R | F1 |
|---:|---:|---:|---:|---:|
| 1 | 103 | .838 | .650 | .732 |
| 2 | 45 | .300 | .467 | .365 |
| 3 | 94 | .786 | .585 | .671 |
| 4 | 29 | .400 | .621 | .486 |
| 5 | 29 | .629 | .759 | .688 |

## 这次改了什么（type5-v1.5）

`utils/rubric_v1.py` 仍是规则引擎，主要改动：

- 国家级主体识别：补全部委/机构全称，按「前 8 字没有外国限定」过滤
  （避免“美国商务部/加拿大央行/美国中央司令部”被当成中国主体）；不再用裸“中央”。
- 5 星：要求「国家级主体 + 同句的发文动作 + 文件词」，不再只因出现“政策/监管/会议/利率”
  就 5 星；“新闻发布会”的“发布”不算发文，“《立案告知书》”不算政策文件。
  另支持中央级会议 headline、部委“应当/不得…”规范表述、行业协会规则→4、地方行业政策→4。
- 4 星：外国央行只有正式利率决议/点阵图才算 4，官员讲话/预测归 1；战事只在新升级、
  直接冲击全球定价（能源/制裁/击落美机等）时 4，常规战报/官员表态 1，局部事故 2。
- 3 星：中国公司名+冒号（含 `金十数据…讯，*ST华幸：` 这种导语后的前缀）→3；
  股票代码+经营事件、标题公司事件、行业规则等分别识别；财务/ETF/监管事件都有专轨。
- 1 星：纯行情、目标价/评级、券商观点、高管一般表态、直播/导流、资金流统计、
  假设/预测（含“同比 0.5%，预期 0.7%”这类实际数据列不再误判）等单独判断。
- 行业规则不再“全文出现行业/产业/价格=4”；外国公司事件要求在事件词实体之后，
  避免“电子产品需求得到订单支撑”误判。

## 已知局限 / 未解决

- 原 20 条人工复验（`annotation/复验样本_20261206_定稿版.xlsx`）由 20/20 变为 **18/20**：
  `W008`（欧洲天然气储备）和 `W017`（欧洲央行就意大利银行税草案表态）现在判 1；
  新 LLM 标签对这类“外国官员表态/行业数据”更多判 1/2，与旧人工 gold 有冲突。
- 确认集混淆：真 3 有 27 条落 2，真 4 有 4 条落 1、4 条落 2；真 5 有 5 条落 2。
  规则对“没有显式发文动作的政策部署”“行业供需综述”“公司产品发布”等仍覆盖不足。
- 没有改 `docs/importance-rubric.md` 的定稿标准文本，只修了实现与评测。

## 语义校准（已实现，本地 config.yaml 已开启）

规则到 69.2% 后继续上探的阻力最小路径：不重写规则，不接在线 LLM，把三套 LLM 标注
当训练数据，做一个本地 embedding 的逻辑回归校准器。

- `train_semantic.py`：bge-small 512d + Qwen3-Embedding 0.6B 1024d，各自 L2 归一化后
  拼接 1536d；numpy 多分类逻辑回归（lam=3e-4，1500 步，lr=.8）；特征文本
  `title + " " + content[:500]`。权重写 `rubric_semantic_weights.json`（89KB），
  最终用三套 900 条标签训练。
- 留一数据集三折（每折 300 条）：纯语义 **74.4% 未加权 / 76.4% 加权**；
  把规则命中档概率 +0.2 后，**confirm 75.0% / 78.1%**
  （fresh 74.3% / 75.6%；fresh 的规则调参用过它，所以只有 confirm 相对可引）。
  相比规则 v1.5 的 confirm 61.0% / 69.2%，加权 +8.9pt。
- 线上入口 `utils/rubric_semantic.py` → `SemanticRubric.classify(title, content, rule_level)`；
  `scheduler.py` 仅在 `importance_rubric.semantic.enabled: true` 时启用，失败/缺模型自动
  退回规则。`config.example.yaml` 已给配置块（默认 false）。
- 速度：冷启动逐条实际约 **0.78s/条**（Qwen3 1.1GB；bge 可命中已有缓存）。
  `importance_floor<=1` 时 scheduler 把语义评分延后到语言过滤 + 去重之后：
  最近一次抓取 2100 条中只有 61 条新 canonical 需要（约 48s，而逐条 2100 条约 27min）。
  纯规则仍是最快路径。
- 复现：`python analysis/rubric_eval/train_semantic.py --cross-val`

## 复现

```powershell
# 规则 v1.5 在最终盲测上的重算
python analysis/rubric_eval/evaluate_eval.py --split all \
  --eval analysis/rubric_eval/rubric_eval_confirm2_1215.json \
  --labels analysis/rubric_eval/labels_confirm2_pass1.json --show-errors 0

# 规则 + 语义校准
python analysis/rubric_eval/evaluate_semantic.py \
  --eval analysis/rubric_eval/rubric_eval_confirm2_1215.json \
  --labels analysis/rubric_eval/labels_confirm2_pass1.json \
  --json-out analysis/rubric_eval/eval_confirm2_semantic.json

# 重建一套（排除已有集）
python analysis/rubric_eval/build_eval.py --seed 20261218 --out analysis/rubric_eval/new.json \
  --exclude-eval analysis/rubric_eval/rubric_eval_1215.json \
  --exclude-eval analysis/rubric_eval/rubric_eval_fresh_1215.json \
  --exclude-eval analysis/rubric_eval/rubric_eval_confirm_1215.json

# 标注（需要 QWEN_TOKEN_PLAN_API_KEY）与合并争议
python analysis/rubric_eval/label_eval.py --eval ... --out labels.json
python analysis/rubric_eval/finalize_labels.py
```
