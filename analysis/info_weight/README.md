# 信息权重体系打样（2026-12-15）

设计文档：`docs/information-weight-system.md`（v0.2）。

## 文件

| 文件 | 用途 |
|---|---|
| `weight_pilot_60.json` | 从 confirm2 的 300 条 v2.0 标签里，每级 12 条分层抽 60 条（seed 20261215） |
| `score_weight.py` | qwen4-max 离线打样：P/M/I/F/D/E/K + has_new_fact / micro_anchor / red_flag |
| `scores_pilot_v01.json` | v0.1 原公式的 60 条（**历史，识别到 E×K 双乘数问题后作废**） |
| `scores_pilot_v02.json` | v0.2 修订 prompt 后重新打的 60 条，含脚本重算的 W 带 |
| `scores_pilot_v02_pass2.json` | v0.2 近重复第二遍（temperature=0.3），用于稳定性 |
| `report_pilot.py` | 一键复算分布、v2 交叉表、Spearman、第二遍一致性与权重敏感性 |

## 做法

- 抽样：按 `labels_confirm2_v2_pass1.json` 的 v2.0 等级分层，每级 12 条；seed=20261215。
- 模型：qwen4-max（config.yaml 的 token-plan endpoint，temperature=0）。
- prompt：`docs/information-weight-system.md` 全文 + 输出 JSON 约束（见 `score_weight.py`）。
- v0.2 prompt_sha：`cc24454b17664239`；usage 89916 in / 4950 out；约 ¥1.05。
- 没有给模型看 v2 标签或旧评分。

## 首轮结论（v0.1 → v0.2）

v0.1 用 `W=基础分×(E/4)×(K/4)`。60 条结果：**W0 54、W1 6**，没有 W2+。
分项均值 E=1.88、K=1.98，两个乘数相乘≈0.23，把一切抹平了。
根因：**能力圈 K 是投资者的个人变量，不是信息固有属性**；v0.1 自己也写了
“个人化决策权重不混入通用信息权重”，却在公式里用了 K。

v0.2 改为 `W=基础分`，E 只做证据闸门/置信备注，K 单独做 personal fit：
`personal_adoption = W × (K/4)`。同时 prompt 明确：行情稿里引用昨日公告/别人
已发布的政策，不是本条新事实。

v0.2 的 60 条（`scores_pilot_v02.json`）：

- **W0 18 / W1 26 / W2 14 / W3 2 / W4 0**
- P/M/I/F/D/E/K 均值：1.13 / 0.77 / 1.03 / 0.73 / 1.42 / 1.78 / 1.88；
  `has_new_fact` 48/60，`micro_anchor` 44/60，`red_flag` 0/60。
- 与 v2.0 importance 的 Spearman = 0.67（相关但不等同）。

| v2.0 | n | W0 | W1 | W2 | W3 |
|---:|---:|---:|---:|---:|---:|
| 1 | 12 | 11 | 1 | 0 | 0 |
| 2 | 12 | 2 | 9 | 1 | 0 |
| 3 | 12 | 2 | 8 | 2 | 0 |
| 4 | 12 | 3 | 6 | 2 | 1 |
| 5 | 12 | 0 | 2 | 9 | 1 |

- W3 仅 2 条（医保个账购商保、消费税征收环节/税率调整）。
- v2=5 的美联储加息落 W2：宏观大事件没有具体微观映射；政治局会议也 W2（部署非规则）。
- 反向例：v2=1 的“零售板块盘初走高”在 v0.1 被旧消费税公告骗到 W2；v0.2 的
  “消息面上引用旧闻不算” 指令修正成 W0（has_new_fact=false）。这是 prompt 调整
  之后的结果，不是同一份 raw score 重算。

## 近重复稳定性（2026-12-15 第二遍）

`scores_pilot_v02_pass2.json`：同一 60 条、同一 v0.2 规则，temperature=0.3；
文档加了 §12 校准记录，所以 prompt_sha=`ecdabf129023c512` 与第一遍
`cc24454b17664239` 略有不同（更保守的扰动复测）；成本约 ¥1.08。

- **W 带一致 56/60 = 93.3%**（不一致：W0↔W1 各2、W2↔W1 2）；`has_new_fact` 一致 58/60。
- W 基础分 Spearman **0.93**；top10 重叠 **8/10**。
- 逐维一致率：P 91.7%、M 93.3%、I 83.3%、D 81.7%、E 81.7%、K 81.7%；
  I/D/E/K 是波动最大的维。
- 权重先验敏感性（只看基础分）：把权重换成
  “价值重 F40”“宏观重 P40/M20”“等权 20%×5”“P 略重”四种方案，与当前
  P30/M15/I20/F25/D10 的 Spearman 为 .93–.99，top10 重叠 8–10 条。
  排名不是某组权重的刀尖巧合，但**这不是“正确性”证据**。

## 限制（尚未做）

- n=60、同一 qwen4-max 的两遍（无人工 gold、无第二模型、无行情结果验证）。
- W 的阈值/权重是**先验**，没有经过校准；W4=0 只能是“这批没有那种事件”。
- `score_weight.py` 只是离线打样；没有接 `scheduler`，不影响线上 importance。
- 下一步：抽 20 条人工复核；再看高 W 与 1–3 年盈利修正/超额收益的关系（数据待补）。

## 复现

```powershell
# 用 v0.2 文档重新打 60 条（需要 QWEN_TOKEN_PLAN_API_KEY）
python analysis/info_weight/score_weight.py --in analysis/info_weight/weight_pilot_60.json \
  --out analysis/info_weight/scores_pilot_v02.json

# 重新抽取 60 条（同 seed；应与 weight_pilot_60.json 完全一致）
python analysis/info_weight/build_pilot.py

# 复算分布/稳定性/敏感性
python analysis/info_weight/report_pilot.py
```
