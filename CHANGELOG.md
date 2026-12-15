# 版本记录（CHANGELOG）

> 项目：股票交易信号捕捉系统 / 财经讯息收集模块
> 当前版本：**v0.14.1**（2026-12-15）

## 关于版本号

项目此前没有使用 git tag，也没有独立的 CHANGELOG。下面的版本号是**按阶段回溯建立**的，用于把“构筑过程”和“优化过程”固定下来；日期取可考据的文件时间、归档时间或交接记录时间，不代表精确提交时间。

版本规则：

- `0.x`：讯息收集模块尚未接入信号分析/回测，`1.0.0` 留给完整交易信号系统；
- `MINOR`：新增能力或架构性调整（如多平台折叠、抓取链路重写）；
- `PATCH`：缺陷修复、数据修复、文档补充。

记录依据：

- 代码与配置文件的修改时间；
- `output/news` 最早归档（2026-08-31）、日志轮转文件（2026-11-03）；
- 上一阶段交接记录（路径迁移、折叠、去重、双入口整理）；
- 2026-12-06 本次实跑日志与数据校验结果。

---

## 一、版本总览

| 版本 | 日期 | 类型 | 主题 | 关键结果 |
|------|------|------|------|----------|
| **v0.14.1** | 2026-12-15 | 整理 | **工作区整理与文件收口** | 14个annotation成果入库；旧日志22.1→5.1MB、旧JSONL 30.3→4.7MB、清14个临时报表；删过时脚本/中间文件；99 tests |
| **v0.14.0** | 2026-12-15 | 规则 | **Rubric v3.0：信息权重 W 唯一主判定** | W0→1…W4→5；RED独立置前；全量新canonical先评W再定importance；旧v2.0/v1.5仅fallback；99 tests |
| **v0.13.0** | 2026-12-15 | 标准 | **重要性 Rubric v2.0 定稿与版本基线** | 影响范围优先；v1.1归档、confirm2 按v2.0重标；代码迁移另起版本 |
| **v0.12.19** | 2026-12-15 | 权重 | 信息权重 W v0.2 训练/复核 + importance 数据对接 | 60条人工精确37/60；300教师语义学生未过；W随importance落库/出表，不改importance数值 |
| **v0.12.18** | 2026-12-15 | 规则 | 重要性 Rubric v1.5 + 4×300 LLM 评测集 | 最终盲测 55.7%→62.7%→76.0%（未加权）；旧 20 人工 18/20 |
| **v0.12.17** | 2026-12-15 | 去重 | Qwen3-Embedding-0.6B 评测 | F1 .922→.933，但 30x 慢 |
| **v0.12.16** | 2026-12-15 | 实验 | cross-encoder reranker 评测 | 未超过 embedding 方案 → 不采用 |
| **v0.12.15** | 2026-12-15 | 去重 | 本地 embedding 接入 topic 层 | 召回 .853→.895（精度 .939） |
| **v0.12.14** | 2026-12-15 | 去重 | LLM 标注集校准 边界规则 | 精度 .87→.985 / .71→.887 |
| **v0.12.13** | 2026-12-15 | 去重 | 双阈值 topic 匹配 | 0.30 兜底 0.22（标题 token） |
| **v0.12.12** | 2026-12-15 | 测试 | 8 天历史 14,755 条大规模回测 | topic 层折 1,411 → 数字闸门后 988 |
| **v0.12.11** | 2026-12-15 | 去重 | 同一事件不同措辞折叠 + 保留最完整 | Skydive 8 条 → 1 条格隆汇 |
| **v0.12.10** | 2026-12-14 | 性能 | 紧凑提示词：用户侧载荷 -15% | 一条一行 `[n] id|来源|重要性|标题|内容` |
| **v0.12.9** | 2026-12-14 | 修复 | 去重预热窗口 + 折叠幂等 | 空跑 4.4s → 3.2s，folded_count 不再涨 |
| **v0.12.8** | 2026-12-14 | 性能 | 第四波：~5.0s → 4.4s | 并发调参 + SQLite 已存在键内存判重 |
| **v0.12.7** | 2026-12-14 | 性能 | 第三波：7.0s → ~5.0s（无 LLM） | 插值定位 / 金十分段 / 页并发调优 / 解析缓存 |
| **v0.12.6** | 2026-12-14 | 性能 | 第二波：86.3s → 7.0s | 格隆汇分段并行、4 源页级并行 |
| **v0.12.5** | 2026-12-14 | 性能 | 一次完整跑 86.3s → 14.2s | 连接复用 / 增量读 / 并行抓取 / 批量落盘 |
| **v0.12.4** | 2026-12-14 | 工具 | 清理 .lock 残留 + 归档模式 | 锁按持有状态清理、`--archive-to` |
| **v0.12.3** | 2026-12-14 | 修复 | 401 定位能力与 Key 来源日志 | 打印 Key 来源 + 鉴权提示 |
| **v0.12.2** | 2026-12-14 | 配置 | 切换到千问 Token Plan + qwen4-max | 端点/模型/价格/Key 解析 |
| **v0.12.1** | 2026-12-12 | 验证 | 实时模式 10 分钟长跑 | 内存 60.8→61.0 MB |
| **v0.12.0** | 2026-12-12 | 压测 | 1000 条压力测试与计划任务 | 528 条分析、成本 0.067 元 |
| **v0.11.9** | 2026-12-12 | 修复 | 500 条压力测试与去重边界 | 高星不再整组豁免 |
| **v0.11.8** | 2026-12-12 | 功能 | LLM token/成本统计 + 自动清理 | 每次运行输出用量 |
| **v0.11.7** | 2026-12-12 | 测试 | 调度器/SQLite 集成回归 | 写入/去重/折叠覆盖 |
| **v0.11.6** | 2026-12-12 | 工具 | 清理运行产生的降级/临时文件 | `_locked/_partial/.stale/.tmp` |
| **v0.11.5** | 2026-12-12 | 修复 | JSONL 工具统一跨进程锁 | 不再静默丢追加行 |
| **v0.11.4** | 2026-12-12 | 修复 | 空 processed 不再报“生成失败” | 日志区分过滤为空与异常 |
| **v0.11.3** | 2026-12-12 | 修复 | 配置 YAML 缩进错误 | config/example 均可正常加载 |
| **v0.11.2** | 2026-12-12 | 修复 | 跨批去重/时区/内存/空报表 | 长时间运行与跨日更稳 |
| **v0.11.1** | 2026-12-12 | 修复 | 防止小子集覆盖全量报表 | 改存 `*_partial_HHMMSS.xlsx` |
| **v0.11.0** | 2026-12-12 | 审计 | 全链路查漏补缺 | 缓存/重试/存储/实时/Excel 修复 |
| **v0.10.8** | 2026-12-12 | 规则 | 同批内利好组合硬去重 | 相同代码集合只保留最高优先级 |
| **v0.10.7** | 2026-12-12 | Prompt | 禁止跨资讯复用受益公司 | 同主题不再套用同一组标的 |
| **v0.10.6** | 2026-12-12 | 修复 | Excel 被占用时自动改存 | 不再 PermissionError 崩溃 |
| **v0.10.5** | 2026-12-12 | 规则 | 汇总/外国消息事件保护 | 360 条合并精确率 97.4% |
| **v0.10.4** | 2026-12-12 | 规则 | 异动 + 业绩/指引按纯行情 | 严重事件仍保留 2 星 |
| **v0.10.3** | 2026-12-12 | 规则 | 补充监管/披露事件排除 | 命中 399→398 |
| **v0.10.2** | 2026-12-12 | 规则 | 样本驱动修正纯行情回退 | 60 条样本：54 纯行情/6 非纯，修正后 0 FP |
| **v0.10.1** | 2026-12-12 | 规则 | 涨跌幅规则增加事件排除词 | 命中 503 → 412 |
| **v0.10.0** | 2026-12-12 | 规则 | 涨跌幅规则覆盖所有股票市场 | A股/港股/美股/ETF 纯行情均降 1 星 |
| **v0.9.9** | 2026-12-12 | 规则 | 涨跌幅规则进一步收窄 | 仅明确 A 股语境；命中降至 55 |
| **v0.9.8** | 2026-12-12 | 规则 | 收紧涨跌幅快讯识别，避免产业价格误杀 | 必须 A 股语境；13 项测试 |
| **v0.9.7** | 2026-12-12 | 规则 | 交易时段涨跌幅快讯降为 1 星 | 无新增事件不按公司/行业升星 |
| **v0.9.6** | 2026-12-12 | 样式 | LLM 报表对齐 incomplete 样式 | 蓝表头、细边框、重要性单元格底色 |
| **v0.9.5** | 2026-12-11 | 性能 | LLM 分析速度优化 | batch30、并发8、历史 id 缓存 |
| **v0.9.4** | 2026-12-11 | 过滤 | 金融/大市值可配置并输出明细 | 公司级过滤日志 |
| **v0.9.3** | 2026-12-09 | 输出 | 移除 complete 分类，统一 LLM 文件名 | `news_YYYYMMDD_raw/processed` |
| **v0.9.2** | 2026-12-09 | 输出 | 分类文件名加后缀 | complete/incomplete/significant 不再同名 |
| **v0.9.1** | 2026-12-09 | 文档 | 漏斗源码分析写入 README | 调用链、字段、公式、口径 |
| **v0.9.0** | 2026-12-09 | 可观测性 | 全链路漏斗日志 | 抓取/LLM/Excel/产物逐层计数 |
| **v0.8.9** | 2026-12-09 | 规则 | 完全移除涨跌幅过滤 | 不再用模拟涨跌幅排除股票 |
| **v0.8.8** | 2026-12-09 | 修复 | LLM JSON 截断与抢救 | max_tokens=12000；截断对象恢复 |
| **v0.8.7** | 2026-12-08 | 可观测性 | 无新增时说明跳过 LLM | 新增日志；回填 limit=0 不截断 |
| **v0.8.6** | 2026-12-08 | LLM | 输入输出落盘与缺失 id 补分析 | payload/results JSONL + 重试 |
| **v0.8.5** | 2026-12-08 | LLM | 取消分析条数硬上限、自适应正文 | 全量分析 + 800/400/200 字 |
| **v0.8.4** | 2026-12-08 | 通路 | 一次抓取多分类转化 | complete 三类；其余两类 |
| **v0.8.3** | 2026-12-07 | 数据 | 清理历史 canonical 异常 | 11/22、12/05、12/06 JSONL/DB 对齐 |
| **v0.8.2** | 2026-12-07 | 存储 | JSONL 去重与新增审计修复 | 跨日期索引、DB 先行门禁、去重预热 |
| **v0.8.1** | 2026-12-07 | 输出 | 入口目录统一为 complete/incomplete/significant | 移除 read/llm 目录 |
| **v0.8.0** | 2026-12-07 | 输出/稳定性 | 按入口分目录、read 去频道、修复 Excel 占用 | incomplete/significant 分离；锁定自动改存 |
| **v0.7.9** | 2026-12-07 | 修复 | 分目录导出 Path 类型错误 | 修复 `'str' object has no attribute 'mkdir'` |
| **v0.7.8** | 2026-12-07 | 输出 | LLM 报表对齐 read 格式 | 内容右侧新增利好列 |
| **v0.7.7** | 2026-12-07 | 输出 | LLM 报表分目录 | processed/ 与 raw/ 分别输出 |
| **v0.7.6** | 2026-12-07 | 输出 | 未处理/处理后双报表 | 同时保留 LLM 原始结果与规则过滤结果 |
| **v0.7.5** | 2026-12-07 | 性能 | Qwen 批量分析降低延迟 | 关闭 thinking、batch=20、并发=3 |
| **v0.7.4** | 2026-12-07 | 分析 | run_complete 回填入口 | 从 DB 读取最近 N 小时，重跑 LLM 并导出回填报表 |
| **v0.7.3** | 2026-12-07 | 依赖 | 补充 openai SDK | Qwen4 分析不再报“需要安装 openai 库” |
| **v0.7.2** | 2026-12-07 | LLM | Qwen4-35B-A3B + 财经分析 prompt overlay | 模型切换、Key 解析、严格 JSON 清洗 |
| **v0.7.1** | 2026-12-06 | 日历 | 官方休市日历半自动检查 | 每日一次、缓存、只提示不自动改表 |
| **v0.7.0** | 2026-12-06 | 日历 | 接入交易所/国务院法定节假日日历 | 批量窗口跨长假；2027 provisional 兜底 |
| **v0.6.9** | 2026-12-06 | 文档 | README 对齐 Rubric v1.0 | 五档类型表、优先级、判定依据说明同步 |
| **v0.6.8** | 2026-12-06 | 存储 | 修复 JSONL 并发写坏与 UTF-8 读取失败 | 跨进程锁、唯一临时文件、原子替换重试、LF 规范化 |
| **v0.6.7** | 2026-12-06 | 重要性 | 抓取入库统一用 Rubric v1.0 重算 | 修复只有 2/3/4 星；1～5 星均可出现 |
| **v0.6.6** | 2026-12-06 | 入口/分析 | complete 去掉重要性、强制 LLM | 不输出重要性列；LLM 失败不回退规则 |
| **v0.6.5** | 2026-12-06 | 入口/功能 | run 三分化：complete / incomplete / significant | incomplete 恢复重要性列；significant 丢弃 <3 星 |
| **v0.6.4** | 2026-12-06 | 定稿 | Rubric v1.0 定稿 | 本周复验 20/20 一致；标注程序关闭；定稿包 |
| **v0.6.3** | 2026-12-06 | 规则/过滤 | 本周复验收口、CLS 付费类型过滤 | W001 删除；19 条已复验全部一致；W021 待复核 |
| **v0.6.2** | 2026-12-06 | 规则/采集 | 7 条裁决落地、VIP 过滤、本周复验样本 | 过滤 193 条不可读；本周 20 条复验样本（1～5 全覆盖） |
| **v0.6.1** | 2026-12-06 | 规则/测试 | Rubric 冲突裁决、冻结、n=20 测试集 | 冲突1=5，2～6按默认；标注程序终止；20 条随机测试集 |
| **v0.6.0** | 2026-12-06 | 规则/校准 | 类型 5 档 Rubric + 第二轮 20 条校准 | 按“信息类型”重写 1～5 档；5 类各 4 条、18 个日期；A/B 校准包 |
| **v0.5.3** | 2026-12-06 | 校准/文档 | 第一轮校准复盘与指导书修订 | 20 条校准 kappa 0.051，未通过；新增“高频误判”表，暂缓第 2 阶段 |
| **v0.5.2** | 2026-12-06 | 工具/数据 | 人工标注工作包（annotation-first） | 280 条时间分散样本；240 core + 40 enrich；双人标注/评估脚本；A/B 指导书压缩包 |
| **v0.5.1** | 2026-12-06 | 文档/规范 | 重要性分级 Rubric | 1～5 级定义、判定树、升降级规则、与当前代码差距 |
| **v0.5.0** | 2026-12-06 | 功能/修复 | 重要性等级可审计化、标签/颜色修正 | 六源统一入口 + `importance_reason`；修正“1=非常重要/3=次要”的反序 |
| **v0.4.1** | 2026-12-06 | 修复/数据 | 输出窗口化、统计口径、JSONL 损坏修复 | read 恢复为周五/周六/周日 3 个文件，共 3027 条；JSONL 0 坏行、0 重复 ID |
| **v0.4.0** | 2026-12-06 | 功能/修复 | 抓取链路修复（金十 404、财联社/格隆汇翻页、翻页上限） | 金十 1373 条、财联社 501 条、格隆汇 727 条；周五 6 个源齐全 |
| **v0.3.2** | 2026-12-01 | 文档 | README 固化“抓取时间范围” | 周二~周五/周一/周末窗口、示例、注意事项 |
| **v0.3.1** | 2026-11-23 | 数据 | JSONL 归档去重工具与历史清洗 | 交接记录：清理 34067 行重复；归档按 source+id 唯一 |
| **v0.3.0** | 2026-11-23 | 功能 | 多平台折叠与“多平台验证[M]” | 去重引擎重写；SQLite/JSONL/Excel/query_db 全链路支持 [M] |
| **v0.2.0** | 2026-11-23 | 重构 | 路径迁移与可移植性 | `PROJECT_ROOT`/`resolve_path`；PyCharm SDK、venv shim、pyvenv.cfg、workspace.xml 修复 |
| **v0.1.1** | 2026-10-31 | 重构 | 双入口拆分与“仅抓取版” | 删除 `run.py`，保留 `run_complete.py` / `run_incomplete.py`；incomplete 6 列 |
| **v0.1.0** | 2026-08-31 | 初始 | 六源采集 MVP | 统一 `NewsItem`、SQLite + JSONL、批量/实时两种模式、重要性分级 |

> 日期说明：v0.1.0 取最早归档日；v0.1.1 取入口文件时间；v0.2.0～v0.3.1 取 2026-11-23 的迁移/折叠备份与文件时间；v0.3.2 取上一阶段交接记录中的运行日。

---

## 二、构筑与优化脉络

### 1. 采集骨架（v0.1.x）

- 6 个信源：金十数据、财联社、东方财富、格隆汇、同花顺、证券时报。
- `BaseSpider` 统一 `fetch()` / `fetch_range()` / 轮询与 WebSocket 接口。
- `NewsItem` 统一字段：来源、标题、正文、发布时间、重要性、关联股票、标签、原始数据。
- `SignalCollector` 负责多源调度、去重、存储、控制台输出和批量统计。
- 存储为 SQLite（`data/news.db`）+ 按天 JSONL（`output/news/news_YYYYMMDD.jsonl`）。

### 2. 数据质量（v0.3.x）

- 去重从“内容哈希”升级为三层：哈希 → 归一化标题 → 字符二元组 Jaccard + 数字一致性。
- 同一报道被多平台转发时不再重复入库，而是折叠到首次收录的主记录：
  - `folded_sources`：重复来源、链接、标题、发布时间；
  - `folded_count`：折叠条数；
  - `is_multi_source`：≥2 个平台时为真，报表来源显示 `[M]`。
- 归档侧提供 `utils/dedupe_jsonl.py`，按 `source + id` 清理历史重复。

### 3. 可运维性（v0.2.0 / v0.1.1）

- 项目移动后曾出现“数据库/日志/Excel 写到旧目录”的问题，引入 `PROJECT_ROOT` 与 `resolve_path()`，所有相对路径统一按项目根目录解析。
- PyCharm SDK 指回新 venv；`.venv` 控制台脚本 shim、`pyvenv.cfg`、`.idea/workspace.xml` 同步修复。
- 入口从单一 `run.py` 拆为：
  - `run_complete.py`：抓取 + 利好分析 + 报表；
  - `run_incomplete.py`：仅抓取，不调用 LLM，Excel 不含“重要性”列。

### 4. 抓取完整性（v0.4.0）

- 之前的批量窗口只覆盖“最新页”，根因不在窗口算法，而在各源的翻页/历史接口：
  - 金十：`flash_YYYYMMDD.js` 对所有日期都 404，旧代码在第一天 404 就整体退化；
  - 财联社：`last_time` 误传毫秒，接口忽略，永远返回最新 50 条；
  - 格隆汇：`popular` 接口忽略 `page`，永远返回最新 50 条；
  - `batch.max_pages=20` 对金十（21 条/页）不足以覆盖周末窗口。
- 改为“游标翻页 + 单页失败不整体放弃 + 保留已抓部分”的策略。

### 5. 输出一致性（v0.4.1）

- 批量模式不再只转换最新一个 JSONL，而是转换“窗口覆盖日期”的所有文件。
- 日志把“抓取到”“通过去重”“实际新入库”拆成三个口径，避免把重复稿算成新增。
- 修复 JSONL 的 U+2028 行分隔符导致的“一条记录被拆成多行”问题，并修复已损坏的 20261205 归档。

---

## 三、详细版本记录

### v0.14.1（2026-12-15）— 工作区整理与文件收口

不改业务逻辑，只做文件归属、去重与清理；完整清单见 `docs/workspace-inventory.md`。

- **该入库的入库**：14 个此前被 `.gitignore` 的 `annotation/` 复验成果（4 xlsx 样本、
  4 分发包 zip、6 报告 csv/json）用 `git add -f` 纳入版本管理；README 明确标注它们是
  v1.1 历史复验，不是当前 rubric。
- **过时文件移除**：`git rm` 5 个 2026-10 的一次性 Excel 修复脚本
  （`fix_excel_by_com*.ps1`、`fix_excel_columns.ps1`、`fix_excel_headers.ps1`、
  `remove_duplicate_columns.py`）与 6 个中间语义训练文件
  （`embeddings60/100.npz`、`teacher100_labels.json`、`build_teacher100.py`、
  `embed_teacher100.py`、`embed60.py`）；只留最终 300 教师/60 人工数据与训练脚本。
- **日志精简**：26 个旧日志压成 `logs/archive/logs_before_20261215.zip`（22.1→5.1MB），
  删除 `logs/rubric_v1_*.py` 临时备份与下载日志；当前日志 1.8MB。
- **output 精简**：删除 14 个 `_partial_`/`_locked_` 临时报表（约1.2MB）和空归档目录；
  旧 JSONL 备份 12 文件 30.3MB→`news_jsonl_bak_20261207.zip` 4.7MB。
- **保留运行数据**：`data/news.db`、`embedding_cache.db`、2 个 canonical 前备份 DB、
  `output/news`/报表、`output/backup`、`output/archive/flash_test` 未删；`config.yaml`
  含密钥继续忽略。清理 10 个 `__pycache__`/`.pytest_cache`。
- **新增文档**：`docs/workspace-inventory.md`（tracked vs runtime、清理明细、复现入口）；
  `README` 项目结构、`analysis/README.md`、`annotation/README.md`、
  `analysis/info_weight/semantic/README.md`、`docs/output-layout.md` 同步。
- **回归**：`python -m unittest discover -q` **99 tests OK**（无代码行为改动）。

### v0.14.0（2026-12-15）— Rubric v3.0：信息权重 W 成为唯一重要性主判定

**方向纠正**：用户确认最初意图——W 不是 importance 旁边的第二轴，而是新的重要性
rubric 本身。v0.12.19 只完成了 W 字段的数据对接，**确实没有改 importance 主判定**；
本版把主判定正式切到 W。旧 v2.0 标准文本归档 `docs/importance-rubric-v2.0.md`，
当前标准 `docs/importance-rubric.md` 重写为 v3.0；v1.1 既有归档保留。

- **映射（用户确认）**：W0→1 / W1→2 / W2→3 / W3→4 / W4→5；
  `importance_band` 保留 W 档原值。RED→`importance=0`、`importance_band="RED"`，
  标签“红旗”，排序单独置前；不压成普通星级，`importance_floor` 与 significant
  过滤对 RED 豁免。
- **全量先 W 后 importance**：`handle_message` 不再调用旧 rubric、不再在 W 前按旧
  importance 丢弃；批量 run 在抓取/语言过滤/去重后，对全部新 canonical 评 W
  （`all_items=True`，不被旧 min/max 截断），再映射 importance、做利好分析与报表。
  实时模式在入库前逐条评 W。
- **落库与报表**：`NewsItem` 新增 `importance_band`；`importance`、`importance_reason`、
  `importance_band`、`info_weight`、`info_weight_band`、`info_weight_reason` 同步写回
  SQLite（自动迁移）、JSONL 和 Excel；raw/processed/JSONL转换都带“信息权重”列；
  排序改为 RED 置前 → importance → info_weight → publish_time。
- **旧规则退位**：`type5-v1.5` 只在 W 关闭/缺 key/全部失败时 fallback，并标
  `importance_band="LEGACY"`；旧 `rubric_semantic` 不再加载。
  `config.example.yaml` 与本地 config 的 `information_weight.enabled=true`，
  min/max=0；`importance_rubric.semantic` 标归档。
- **验证**：真实 LLM smoke 2条：W2→3星、W1→2星（usage 1 call / 5809 in / 173 out /
  ¥0.063）；`python -m unittest discover -q` **99 tests OK**（新增 W映射/RED排序、
  批量/实时W链路、W失败fallback、字段与持久化测试）。
- **保留限制**：W 仍为 qwen4-max + v0.2 prompt；300教师语义学生未过人工门槛；
  60条人工完全一致37/60、±1档57/60；W4 未在60条出现；无行情验证，不能当买卖信号。

### v0.13.0（2026-12-15）— 重要性 Rubric v2.0 定稿与版本基线

将已拍板的 **重要性 Rubric v2.0（影响范围优先）** 正式纳入版本基线；本版先固定标准与
文档，**代码迁移另起实现版本**（当前线上仍是 `type5-v1.5 + 语义校准`）。

- 标准文本：`docs/importance-rubric.md` **v2.0**（2026-12-15 已拍板）；
  v1.1 原文归档 `docs/importance-rubric-v1.1.md`，改革审议记录
  `docs/rubric-review-20261215.md`（顶部状态已同步为“v2.0 已拍板并生效”）。
- v2.0 核心：先过“新增可验证事实”闸门，再按“能直接重定价的资产范围”分 5 档；
  D1 影响范围优先；D2 国家部委单一行业政策 5→4；D3 验收主指标改为加权 F1@≥3，
  新增加权 recall@≥4 护栏。
- 同题 confirm2 的 300 条已按 v2.0 重标，标签留档
  `analysis/rubric_eval/labels_confirm2_v2_pass1.json`；这是新标准的 gold 候选，
  不冒充旧 `v1.5` 线上成绩。
- 版本追溯：v2.0 定稿内容已包含在提交 `8787604` 并已推送；本次补齐
  CHANGELOG（顶部版本行 + 总览表 + 详细段）、README 版本行、tag `v0.13.0`
  与 GitHub Release，形成可追溯标准基线。本基线也包含已发布的 v0.12.19 W 工作。

### v0.12.19（2026-12-15）— 信息权重 v0.2 训练/复核 + importance 数据对接

**W 体系**：外部长期价值第二轴（0–100，W0–W4/RED），`W=100×(0.30P+0.15M+0.20I+0.25F+0.10D)/4`；
硬闸门（无新事实W0、E/D低封顶W1、无micro_anchor封顶W2、red flag RED）；K 独立。
设计/实验见 `docs/information-weight-system.md`、`analysis/info_weight/`。

- shadow：`utils/information_weight.py` + `information_weight_shadow.py` + scheduler；
  写 `output/information_weight/weights_YYYYMMDD.jsonl`，缓存、失败降级、不改 importance。
- 人工复核 3 批共60条（dev20+holdout1 20+holdout2 20）：v0.2 完全一致 **37/60=61.7%**，
  ±1档 **57/60=95%**；v0.3/v0.4 候选均未在未见 holdout 上优于 v0.2，归档不采用。
- 自主训练：给 confirm2 全量补标得到300条 v0.2 LLM教师W；bge+Qwen3 语义学生 5折CV教师一致67.6%，
  但人工仅20/59（v0.2 36/59）→ 否决；五维calibrator/权重/阈值搜索均无稳定提升。
  **结论：仍用 v0.2 clean prompt+规则；训练脚本与报告留档在 `analysis/info_weight/semantic/`。**
- **importance 数据对接**：`NewsItem` 新增 `info_weight/info_weight_band/info_weight_reason`；
  W 在利好分析后、Excel 导出前计算并写回 SQLite 三列（自动迁移）+ JSONL；
  raw/processed/JSONL Excel 在存在 W 时于“重要性”后输出“信息权重”列；
  排序 `importance → info_weight → publish_time`（W 仅次级键）。`importance` 数值/筛选不变。
  shadow 缺 key/失败时字段为空、主流程不阻断。
- 回归：**95 tests OK**（新增5项字段/存储/Excel对接测试）。

### v0.12.18（2026-12-15）— 重要性 Rubric v1.5 + 独立 LLM 评测集

`utils/rubric_v1.py` 从 `type5-v1.4` 升到 `type5-v1.5`；`docs/importance-rubric.md`
的定稿标准文本没有改，只修实现和加离线评测。

- 新建 `analysis/rubric_eval/`：`build_eval.py` 按月分层抽样、`label_eval.py`
  用 qwen4-max 按 Rubric 全文离线标注、`finalize_labels.py` 多数裁决、
  `evaluate_eval.py` 出未加权 + 分层反加权指标。
- 四套互不相交各 300 条（已排除 annotation 的 40 条 URL）：tune1 / fresh 为调参集，
  confirm 为阶段确认，**confirm2 为方案冻结后的最终盲测**。标注 prompt 不给模型看
  自动等级；第一套 3 遍裁决（283/300 一致，17 条争议），其余单遍。LLM 总成本约 ¥13.8。
- 阶段确认 confirm：v1.4 基线 53.3% / 57.5% → v1.5 61.0% / 69.2%（未/加权）。
  **最终盲测 confirm2：v1.4 55.7% / 62.6% → v1.5 62.7% / 67.9% → v1.5+语义 76.0% / 81.6%**。
  tune1 上 93% 是样本内成绩，不能当泛化。
- 规则改动要点：国家级主体全称 + 同句发文动作/文件词（不再因“政策/监管/利率”字样
  升 5）；外国央行只认正式决议/点阵图，战事只认新升级/全球定价冲击；公司前缀、
  股票代码、行业规则/地方政策、目标价/券商观点、纯行情等单独判断。
- 回归：`python -m unittest discover -q` **78 tests OK**（9 个 Rubric 边界 + 3 个
  语义校准/调度集成用例）。
  旧 20 条人工复验为 18/20（W008/W017 与新的 LLM 标注边界冲突，见评测 README）。
- 新增语义校准器（本地 `config.yaml` 已开启，`config.example.yaml` 默认关闭）：
  `utils/rubric_semantic.py` +
  `analysis/rubric_eval/train_semantic.py`，bge（512d）+ Qwen3（1024d）拼接后 numpy
  逻辑回归，900 条 LLM 标签训练。留一数据集 CV 纯语义 74.4% / 76.4%（未/加权），
  规则命中档 +0.2 后最终盲测 confirm2 76.0% / 81.6%（规则 62.7% / 67.9%）。
  scheduler 仅 `importance_rubric.semantic.enabled: true` 时启用；缺模型/失败
  自动退回规则。`importance_floor<=1` 时语义延后到语言过滤+去重之后：
  最近一次抓取 2100 条中只有 61 条新 canonical 需要，按 0.78s/条估约 48s；
  若每条都算约 27 分钟。Qwen3 模型 1.1GB。

### v0.12.17（2026-12-15）— Qwen3-Embedding-0.6B 评测 + embedding 支持本地 model_path

reranker 没带来提升，换更强的 embedding 模型试：从 ModelScope 下
`Qdrant/Qwen3-Embedding-0.6B-onnx`（ONNX int8，1024 维，1.12GB）到
`%FIN_WORKSPACE%\models\Qwen3-Embedding-0.6B-onnx`（repo 外目录）。

**结果（336 对标注）**

| 规则 | 精度 | 召回 | F1 |
|---|---|---|---|
| 当前默认 lex OR bge≥.82 | .922 | .922 | .922 |
| **lex OR qwen≥.82** | **.927** | **.938** | **.933** |
| qwen 单独 ≥.78 | .944 | .915 | — |
| qwen 单独 ≥.80 | .955 | .895 | — |

**代价**：563 条文本 embedding 228.5s（0.41s/条）vs bge-small-zh 7.2s（13ms/条）≈ 30x。
→ 默认仍用 bge-small-zh；Qwen 作为可选升级：
`embedding.model: "Qwen/Qwen3-Embedding-0.6B-Q"` + `embedding.model_path`。
`EmbeddingStore` 新增 `model_path`（走 fastembed `specific_model_path`）。

- 66 tests OK；`analysis/dedupe_pairs_qwen_emb.json` 留档

---

### v0.12.16（2026-12-15）— cross-encoder reranker 评测（未采用）

想继续逼近 LLM 判断，试了重排模型 `BAAI/bge-reranker-v2-m3-int8`
（fastembed `TextCrossEncoder`，ONNX int8，570MB）：

- hf-mirror 下载被限速（~70KB/s），改从 **ModelScope** 拉（12.5MB/s，46s 完成）
- 对 336 对标注逐对打分（正向 + 反向），sweep 阈值
- 结果：rerank 单独 P/R 最好只到 .84/.75 或 .795/.915；与 base 规则组合也不能提升
  （base P .922 / R .922；base AND rerank≥-2 → .924/.899；OR rerank≥4 → .890/.942）
- **不接入生产**：多 570MB 模型 + 每对 ~150ms，换不来精度
- 数据留在 `analysis/dedupe_pairs_rerank.json`（`rerank` / `rerank_rev`）

---

### v0.12.15（2026-12-15）— 本地 embedding（bge-small-zh）接入 topic 层

**动机**：纯词面规则在「同事件不同措辞」上已到天花板（P .940 / R .853）。
按用户要求不引入 LLM，改用**本地 embedding 模型**（不是生成式 LLM，不联网、不花钱）。

**新增 `utils/embeddings.py`**

- `EmbeddingStore`：fastembed（ONNX Runtime）+ `BAAI/bge-small-zh-v1.5`（512 维，~90MB，CPU）
- sqlite 缓存 `data/embedding_cache.db`（key = sha1(model|text)），一次算好长期复用
- 首次加载自动走 `HF_ENDPOINT=https://hf-mirror.com`；模型/库缺失 → `available=False`，自动退回词面

**接入 `_find_topic_similar`**：词面规则（双阈值 + 同源/4-gram 闸门）没过时，
若 embedding 余弦 >= `topic_embedding_threshold`（默认 0.82）→ 判为同一事件。
`last_topic_esim` 记录兜底命中的语义余弦。

**engine 级评测（LLM 标注 336 对）**

| 规则 | 精度 | 召回 |
|---|---|---|
| 词面 | .940 | .853 |
| **+ embedding ≥ 0.82** | **.939** | **.895** |
| + embedding ≥ 0.80 | .932 | .899 |
| + embedding ≥ 0.76 | .908 | .922 |

- 折叠数：12-08 117→121、12-14 160→163（embedding-only 4 / 11 条）
- Skydive 8 条仍 1 组；66 tests OK；today-window 端到端 24.6s 正常
- 依赖：`fastembed>=0.10.0` 已加 requirements.txt
- 配置：`dedup.fold.embedding: {enabled, model, threshold, cache_path}`

---

### v0.12.14（2026-12-15）— 用 LLM 离线标注集校准：同源闸门 + 4-gram 闸门

LLM 只用于**离线建评测集**（`analysis/`），线上 dedupe 不调用 LLM。

**评测集**：12-14 的 184 对 + 12-08 的 152 对 topic 候选，qwen4-max 判 Y/N
（Y=同一事件）。12-14 158Y/26N，12-08 100Y/52N → 平 0.22 的精度只有
85.9% / 65.8%，说明「同话题不同事件」很多。

**特征**：4-gram 重叠（g4）、正文 bigram Jaccard、数字重叠、同源，区分度最高。

**新增两道闸门**（`_find_topic_similar`）

1. 同源 pair 要求 cos >= 0.50（同源多是同一栏目的不同期/不同更新）
2. cos < 0.45 时要求 4-gram 重叠 >= 0.15（只是共享几个词不算同一份内容）

**结果**（对 LLM 标签）

| 规则 | 12-14 P / R | 12-08 P / R |
|---|---|---|
| flat 0.22 | .859 / 1.0 | .658 / 1.0 |
| 双阈值 tiered | .872 / .949 | .707 / .940 |
| **+ 两道闸门** | **.985 / .816** | **.887 / .860** |

- Skydive 8 条仍 1 组；折叠数 12-14 187→160、12-08 156→117
- 66 tests OK；评测集与字段说明见 `analysis/README.md`
- 结论：纯词面规则能把精度拉到 .89~.99，残余错误是「同话题不同事件」的语义边界

---

### v0.12.13（2026-12-15）— 双阈值 topic 匹配：0.30 默认 + 标题 token 0.22 兜底

**问题**：一刀切把阈值提到 0.30 → Skydive 8 条会裂回 2~3 组（两条短稿余弦
只有 0.27 / 0.28，但标题里都顶着「Skydive」这个 event token）。

**规则**（`DedupEngine._find_topic_similar`）

```text
cos >= topic_threshold (0.30)                      → 收
cos >= topic_title_threshold (0.22) 且 双方标题共享同一罕见英文词 → 收
```

`_Record` 新增 `title_tokens`（标题级英文词，随折叠合并）；两个阈值都进
`dedup.fold.*` 配置（`topic_threshold` 默认 0.30、`topic_title_threshold` 默认 0.22）。

**验证**

- Skydive 8 条：仍是 1 组（0.30 下 2 条短稿靠标题 token 收进来）
- 12-14：folds 179（flat 0.22 是 187，纯 0.30 是 topic 169）
- 5 天（12-08/09/12/14/15）：tiered 598 vs flat 0.22 639
- 0.22~0.30 靠标题 token 进的 8 对里，3~4 对仍可疑
  （Dario Amodei×Anthropic CEO、MiniMax×DeepSeek Flash）→ 仍不是完美解
- 66 项测试通过

---

### v0.12.12（2026-12-15）— 8 天 14,755 条历史回测 + topic 层数字一致性闸门

**怎么测的**：取 DB 里 12-08 ~ 12-15 八天的 14,755 条讯息，逐日建引擎
（先用前一天 48h 做 seed，fuzzy 关；再把当天按 len(content)+len(title) 降序跑 check），
和「关掉 topic 层」的基线比。

| 口径 | 折叠数 |
|---|---|
| 旧规则（topic 关闭） | 94 |
| topic 层 `0.22` | 1,411 |
| `0.22` + 数字一致闸门 | **988** |

- 抽样 25 条新增 pair：约 18 条确属同一事件，7 条是同日不同新闻（如
  「Dario Amodei 年度人物」×「Anthropic CEO 自曝…」）→ 0.22 偏低会给误合并
- 在 topic 层加 `numbers_compatible` 闸门（与 fuzzy 同规则）→ 12-14 当天 245 → 184 条
- `last_topic_cos` 记录最近一次 topic 匹配的余弦（回测用）
- 12-14 数字闸门后的余弦分布：≥0.22 184 / ≥0.25 181 / ≥0.30 165 / ≥0.35 143 / ≥0.40 123
- 66 项测试通过
- **结论：0.22 仍偏激进，建议把 `topic_threshold` 提到 0.30+ 再上线**（本次未改默认值）

---

### v0.12.11（2026-12-15）— 去重：同事件不同措辞 + 保留最完整的一篇

**症状**：2026-12-15 的 incomplete 里「OpenAI 推出 Skydive」出现 8 次（金十 3、东财 2、
财联社 / 格隆汇 / 同花顺 各 1），没折叠。标题 Jaccard 仅 0.07~0.39（标题都改写过了），
连 `tj>=0.30` 的准入门槛都过不了；而且旧逻辑谁先扫到谁当 canonical（这次先扫到的
是最短的 43 字金十快讯），不是最完整的那篇。

**改动**

- `DedupEngine` 新增第 4 层 `_find_topic_similar`：
  候选 = 共享罕见英文词（≤12 条记录共享，如 skydive）；
  判定 = 全文（标题+正文）字符 bigram **TF-IDF 余弦 ≥ 0.22**（`dedup.fold.topic_threshold`）。
  实测这 8 条相互余弦 0.25~0.94，无关 OpenAI 新闻最高 0.19 → 阈值 0.22 能收成一组不误伤
  （`_df` / `_token_index` 随 `_register` 注册与淘汰维护）
- `start_batch`：全源汇总后按 `len(content)+len(title)` **降序**处理 →
  同一事件最完整的那篇先登记，成为 canonical；旧逻辑按源顺序 + 时间正序
- 数据修复：8 条 skydive 合并到最完整的 `gelonghui_2810243`（298 字），
  folded_sources 11 条，删 7 行 DB + JSONL；重跑 today 窗口确认它们被折回去（skydive 行数 1）
- 66 项测试通过

---

### v0.12.10（2026-12-14）— 紧凑提示词（用户侧载荷 -15%，解析质量不变）

**改动**

- `_build_news_text`：每条压缩成一行 `[n] id|来源|重要性|标题|内容`，换行压平，
  content 与 title 完全相同时省去 content；删掉每条 40+ 字符的中文标签与缩进
- 1564 条样本：news_list 字符 394,960 → 338,317（**-15%**）
- **system prompt 未动 → cache_key 不变**，已缓存的 1564 条结果仍然有效
- `_USER_PROMPT_TEMPLATE` 增加一行格式说明

**验证**

- API 抽样 15 条：15/15 解析成功；与旧结果有 5 条空数组差异，但用旧格式重跑同样
  （15 条全空）→ 属于 LLM 自身的随机性，不是格式导致
- 更新 2 处断言旧格式的测试 → 66 项测试通过

---

### v0.12.9（2026-12-14）— 去重预热盖住窗口 + 折叠幂等 → 空跑 3.2s

**根因**（上一轮没走通的那条路）

- `_seed_dedup_from_db` 只预热 48h，但批量窗口是上一交易日收盘 → 现在
  （周末 79.8h）。窗口内 48h 之前的老稿，每轮都被当成全新稿重新注册
  canonical（folded_sources 空、is_multi False）→ 折叠状态从零重建 →
  每轮都写库、写 JSONL → `folded_count` 每跑 +1（曾到 max 90 / sum 17774）；
- 于是 JSONL 每轮必变，导出签名永远匹配不上，签名跳过导出也就形同虚设。

**改动**

- `_seed_dedup_from_db`：批量模式下预热小时数取
  `max(去重窗口, 批量窗口跨度 + 1)`，limit 5000 → 20000
  （实测加载 79.8h / 3622 条，"多平台验证"日志 703 → 0）
- `_fold_duplicate` 幂等化：同平台同 id 直接 no-op；命中已记在
  `folded_sources` 的重复直接 return（不再 += folded_count）；
  同源重复也记入 folded_sources；匹配条件放宽为 id 相同或 url/title 相同
- 数据修复：`folded_count` 按去重后的 `folded_sources` 长度重算
  （max 90 → 9，sum 17774 → 8269）

**验证**

- 第 1 轮 4.1s；第 2 轮 **3.2s**：日志「[JSONL转换] 输入未变化…跳过本轮导出」
- 无新增时 JSONL 已稳定（mtime 不再变），folded_count 不再增长
- 66 项单元测试通过

---

### v0.12.8（2026-12-14）— 第四波：~5.0s → 4.4s

**改动**

- 金十 `SLICES` 8 → 16：2.08s → 1.19s（1712 条仍一致）
- 同花顺 / 证券时报 `page_parallel` 5 → 12：1.67s → 1.03s / 1.01s
- 格隆汇 `PARALLEL_SEGMENTS` 12 → 16：2.15s → 1.96s
- `SQLiteStorage`：懒加载 `(source, source_id)` 全集到内存，已在库里直接返回
  False、不碰数据库；重复运行时 2000+ 次 INSERT OR IGNORE + commit 省掉约 0.45s

**验证**

- 完整跑 4.4s（无 LLM；此时无新增入库），墙钟含进程启动 5.2s；
- 66 项测试通过；各源返回条数与改动前一致（金十 1712，格隆汇 1125，财联社 733，
  东财 910，同花顺 632，证券时报 432）。

---

### v0.12.7（2026-12-14）— 第三波：7.0s → ~5.0s（无 LLM）

**改动**

- 格隆汇：二分（约 16 次探测）→ 插值割线法（3–5 次）；并行段 6 → 12；
  4.36s → 2.15s（1125 条 id 集合与串行一致）
- 金十：按时间窗切 8 段并发走 `max_time` 游标（游标就是时间，各段独立）；
  4.6s → 约 2.2s（1712 条与单段一致）
- 东方财富 `page_parallel` 5 → 8：2.54s → 1.70s（设 12 反而 2.72s，并发过高等限流）
- `jsonl_to_excel.parse_jsonl_file` 加 `(路径, 大小, mtime)` 缓存：
  incomplete / significant 两个目标不再各解析一遍同样的日文件（1.10s → 1.02s）

**验证**

- 格隆汇插值版 vs 串行：1125 = 1125；金十 8 段 vs 单段：1712 = 1712
- 无 LLM 的完整跑 5.5s；再调段数/并发后实测约 5.0s（含 1 条新品的 LLM 分析时为 8.0s，其中 LLM 3s）
- 66 项测试通过

---

### v0.12.6（2026-12-14）— 性能第二波：7.0s；清 67 行死代码

**背景**（14.2s 那一轮之后，抓取 12s 是瓶颈）

- 格隆汇 `liveId` 游标只能顺着一页页翻：75 页 × 0.16s ≈ 12s；
- 东方财富 11.2s、同花顺 6.0s、证券时报 5.1s：无状态页码接口却串行翻页；
- 15 分钟一次的 `ua.random` 生成约 1.8ms/次。

**改动**

- `GelonghuiSpider.fetch_range` 重写：先二分定位窗口起点的 liveId，
  再把 id 区间切 6 段并发走游标；按 id 去重 + 时间过滤，结果与串行一致。
  实测 11.86s → 4.36s，1125 条 id 集合 missing 0 / extra 0。
- `BaseSpider.fetch_range` 增加 `page_parallel`：一次并发预取 N 页；
  东方财富 / 同花顺 / 证券时报 = 5，游标型（财联社）保持 1。
- 删除 7 个无引用的顶层函数（67 行）：`get_stock_name`、`is_all_non_main`、
  `get_nested`、`_is_all_finance_benefit`、`analyze_benefit`、`is_covered`、
  `key_looks_like_token_plan`。

**验证**

- 同窗口完整跑：86.3 → 14.2 → **7.0s**（约 12 倍）；本次无新增、无 LLM 调用；
- 格隆汇并行 vs 串行：1125 = 1125，id 集合完全一致；
- 东财 / 同花顺 / 证券时报：并行与串行结果一致（东财因翻页期间数据流动有 1–2 条竞态出入），
  mock 页数据测试 91 = 91 一致；
- 66 项单元测试通过。

---

### v0.12.5（2026-12-14）— 性能：完整跑 86.3s → 14.2s

**背景**

- 一次 complete 的 86.3 秒里，抓取 76 秒、LLM 9 秒、导出 1 秒；
- 抓取 76 秒是 6 个源**串行**；`SQLiteStorage.save` 每条都 `aiosqlite.connect()`（19ms/条）；
- `JsonFileStorage` 每存一条重读整天 6MB 的 JSONL；一次运行 1699 次折叠 → 1699 次整文件重写；
- `DedupEngine._find_similar` 对 5000 条预热记录逐个算 bigram Jaccard。

**改动**

- `SQLiteStorage`：复用同一条 aiosqlite 连接 + `journal_mode=WAL`、`synchronous=NORMAL`；
  新增 `update_fold_batch`（executemany + 一次 commit）；`close()` 显式关连接；
  实测 `save` 19.05 ms → 0.19 ms/次（约 100 倍）
- `JsonFileStorage`：`_get_known_keys` 改增量读，记住字节偏移，不再整文件重解析；
  新增 `update_items_batch`：按日期分组，一天的文件只读一次、写一次
- `DedupEngine`：标题 bigram 倒排索引先筛候选（`|A∩B| >= 0.30|A|`），再按原顺序做完整判定，
  与逐个扫描结果完全一致，并加 `test_dedup.py` 等价性测试
- `scheduler.start_batch`：6 个数据源 `asyncio.gather` 并行抓取，抓完仍按原顺序逐源处理
- 批量模式折叠落盘延后到所有源处理完统一 flush（内存累积 → 一次批量写）
- 测试 63 → 66 项（新增 SQLite/JSONL 批量更新、去重索引等价性）

**验证（同一 12-11~12-14 窗口）**

| 运行 | 耗时 | 说明 |
|---|---|---|
| 06:50 基线 | 86.3s | 抓取 76s（串行）+ LLM 9s + 导出 1s |
| 21:15 | 94.0s | 并行抓取+连接复用后，但多出 219 条 LLM 分析（45s） |
| 21:16:59 | 43.8s | 加去重索引后；本次无新增，无 LLM 调用 |
| 21:18:18 | **14.2s** | 折叠改批量落盘后；本次无新增，无 LLM 调用 |

非 LLM 部分 86.3s → 14.2s，约 6 倍；LLM 分析耗时不在本次优化范围内。
66 项单元测试通过。

---

### v0.12.4（2026-12-14）— 清理 .lock 残留与归档模式

**背景**

- `jsonl_io.file_lock()` 只加锁不删文件，每写过一天就留一个 0 字节 `.lock`；
- `cleanup_artifacts` 原先只处理 `_locked_/_partial_/.stale/.tmp`，锁文件永远不回收；
- 2026-12-06/07 的迁移备份被手工塞进 `output/news/backup/`，与业务数据目录混放。

**改动**

- `find_stale_locks()`：只有**能独占打开**（无进程持有）且 **mtime 超过 60 秒**的锁才回收；
- 探测用 `r+b` 只读打开，不刷新 mtime（用 `a+b` 写 `\0` 会让第二轮探测漏掉同一文件）；
- `cleanup(..., include_locks=)` 把锁并入清理结果，返回 `locks_found` / `locks_removed`；
- 新增 `archive()` 与 `--archive-to LABEL`：不删除，移到 `output/archive/<LABEL>_<时间戳>/`；
- 新增 `--no-locks` 保留锁不处理；
- 新增 `docs/output-layout.md`，`output/README.md` 改为指向该文档。

**验证**

- 新增 5 项测试：陈旧空闲锁删除、60 秒内锁保留、被 `file_lock` 持有的锁保留、
  `--no-locks` 跳过、归档模式搬运而非删除；
- 63 项单元测试通过；
- 实跑预览：`找到 0 个（其中 .lock 0 个）`（整理后已被清空）。

---

### v0.12.3（2026-12-14）— 401 定位能力

**背景**

- 切到 Token Plan + qwen4-max 后出现 `401 Invalid API-key`；
- 实测端点与模型均正确（Token Plan Key 直连 HTTP 200）；
- 401 来自用了按量计费的 `DASHSCOPE_API_KEY`。

**改动**

- 新增 `resolve_api_key_with_source()`，返回 `(key, 来源名)`；
- 启动时打印来源：
  ```text
  [利好分析] API Key 来源: QWEN_TOKEN_PLAN_API_KEY
  ```
- Token Plan 端点 + `DASHSCOPE_API_KEY` 时提前告警；
- 401 时输出可执行提示：端点、模型、应使用的 Key 变量；
- 404 / 模型不存在也分别给出提示。

**验证**

- 同一 Key 直连 Token Plan 端点 HTTP 200；
- 项目内实跑：来源 `QWEN_TOKEN_PLAN_API_KEY`，无 401，正常返回用量；
- 仅设 `DASHSCOPE_API_KEY` 时正确打印告警与鉴权提示；
- 58 项单元测试通过。

---

### v0.12.2（2026-12-14）— 切换到千问 Token Plan + qwen4-max

**配置变更**

- `base_url` 改为 Token Plan 中国区端点：
  ```yaml
  base_url: "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
  ```
- `model` 改为：
  ```yaml
  model: "qwen4-max"
  ```
- `batch_size` 30 → 15；
- `concurrency` 8 → 4；
- 价格改为 qwen4-max 按量原价（元/百万 token）：
  ```yaml
  pricing:
    input_price_per_m: 10
    output_price_per_m: 30
  ```
- `results_dir` 改为 `./output/qwen4max`，避免命中旧模型的缓存指纹。

**Key 解析**

- `base_url` 含 `token-plan` / `qwencloud` 时，按顺序读取：
  ```text
  QWEN_TOKEN_PLAN_API_KEY
  TOKEN_PLAN_API_KEY
  DASHSCOPE_API_KEY
  ```
- 新增对应单元测试。

**验证**

- 配置 YAML 可正常加载；
- 57 项单元测试通过；
- 用现有 `DASHSCOPE_API_KEY` 请求 Token Plan 端点返回 401，说明该 Key 不是 Token Plan 凭证，需要换成 Token Plan 专用 Key。

---

### v0.12.1（2026-12-12）— 实时模式 10 分钟长跑

**测试**

- 单源金十 polling，每 20 秒一次；
- 连续运行 10 分钟；
- 写入 28 条；
- 进程保持常驻；
- Python 进程 WorkingSet：
  ```text
  5 分钟：60.8 MB
  10 分钟：61.0 MB
  ```

**结论**

- 未发现明显内存增长；
- 实时模式生命周期修复有效；
- 测试库/日志已清理。

---

### v0.12.0（2026-12-12）— 1000 条压测与定时清理

**1000 条真实压测**

- 读取最近 72 小时 1000 条；
- 重要性过滤 472 条；
- 实际分析 528 条；
- 匹配 528/528；
- 有受益公司 148 条；
- 54 次 LLM 调用；
- 输入 175,217 tokens，输出 39,643 tokens；
- 按 qwen3.7-flash 中国区价格估算 0.066758 元；
- 1 次格式异常，补分析后无缺失。

**去重结果**

- 多股票重复组合已清空；
- 剩余 14 组均为单只股票重复，按 `dedup_single: false` 保留。

**成本单价**

- 填入 qwen3.7-flash 中国区原价：
  ```yaml
  pricing:
    input_price_per_m: 0.2
    output_price_per_m: 0.8
  ```

**定时清理**

- 新增：
  - `scripts/run_cleanup.ps1`
  - `scripts/install_cleanup_task.ps1`
- 已注册 Windows 计划任务：
  ```text
  EconomyFinance-Cleanup
  每天 03:30
  ```
- 实际手动触发验证：`LastTaskResult=0`。

**测试**

- 56 项单元测试通过。

---

### v0.11.9（2026-12-12）— 500 条压测与去重边界

**500 条真实压测**

- 读取最近 72 小时 500 条；
- 重要性过滤 318 条；
- 实际分析 182 条；
- 匹配 182/182；
- 有受益公司 26 条；
- 21 次 LLM 调用；
- 输入 60,608 tokens，输出 11,743 tokens；
- 1 次格式异常，自动补分析后无缺失。

**去重修复**

- 高重要性不再让整组豁免：
  - 之前两条 5 星同组合会全部保留；
  - 现在高星只影响“保留哪一条”，不会让整组跳过。
- 全部命中缓存时也执行跨批去重：
  - 之前 `not to_analyze` 直接 return，缓存回填的重复组合不会被清理；
  - 现在缓存命中路径同样会去重并写回。

**验证**

- 压测后仅剩单只股票组合重复（按配置 `dedup_single: false` 不处理）；
- 多股票重复组合已清空；
- 56 项单元测试通过。

---

### v0.11.8（2026-12-12）— LLM 用量与自动清理

**LLM 用量**

- 记录每次运行：
  - 调用次数；
  - 输入 tokens；
  - 输出 tokens；
  - 总 tokens；
  - 估算成本。
- `config.yaml` 新增：
  ```yaml
  llm:
    pricing:
      input_price_per_m: 0
      output_price_per_m: 0
  ```
- 实测 10 条分析：1 次调用，输入 3048 tokens，输出 481 tokens。

**自动清理**

- 每次批处理/回填结束后按配置清理：
  ```yaml
  output:
    cleanup:
      enabled: true
      dir: ./output
      days: 7
      apply: true
  ```
- 清理 `_locked`、`_partial`、`.stale`、`.tmp`。

**测试**

- 55 项单元测试通过。

---

### v0.11.7（2026-12-12）— 调度器/SQLite 集成回归

**新增测试**

- `test_scheduler_integration.py`
  - 同一 source+id 写入两次只存一条；
  - 第二次识别为轮询重复；
  - DB 与 JSONL 行数一致。
- `test_storage.py`
  - SQLite `save` 新增/重复返回正确；
  - `update_fold` 后 `folded_count` / `is_multi` 可读回；
  - JSONL 局部更新不覆盖原字段。

**验证**

- 54 项单元测试通过；
- 实时模式真实运行 30 秒，写入 25 条，进程保持常驻；
- 300 条真实 LLM 测试已验证跨批去重与缓存。

---

### v0.11.6（2026-12-12）— 运行产物清理工具

**新增**

```text
utils/cleanup_artifacts.py
```

默认预览，只处理超过指定天数的：

```text
*_locked_*.xlsx
*_partial_*.xlsx
*.stale
*.tmp
```

用法：

```powershell
python -m utils.cleanup_artifacts --days 7
python -m utils.cleanup_artifacts --days 7 --apply
```

**测试**

- 新增 `test_cleanup.py`；
- 52 项单元测试通过。

---

### v0.11.5（2026-12-12）— JSONL 工具统一跨进程锁

**问题**

- `backfill_importance.py`、`dedupe_jsonl.py` 直接读文件后写固定 `.tmp`；
- 与正在运行的抓取进程并发时，可能丢掉读取之后追加的新行；
- 两个工具同时运行会争用同名临时文件。

**修复**

- 新增 `utils/jsonl_io.py`：
  - 与 JsonFileStorage 一致的跨进程文件锁；
  - 唯一临时文件；
  - `fsync` + 原子替换 + 重试。
- 两个工具在 apply 模式下先加锁再读取/写回。

**测试**

- 新增 `test_jsonl_tools.py`；
- 51 项单元测试通过。

---

### v0.11.4（2026-12-12）— 空 processed 日志语义修复

**问题**

- 过滤后没有满足主板/市值/星级条件的数据时，`export_to_excel` 返回空；
- 调度器打印“报表生成失败”，实际是正常过滤为空，容易误判故障。

**修复**

- 改为提示“过滤后无满足条件的利好数据，跳过 processed”；
- 同时输出本次输入条数；
- 真实异常仍由上层捕获并记录 ERROR。

**测试**

- 50 项单元测试通过。

---

### v0.11.3（2026-12-12）— 配置 YAML 缩进修复

**问题**

- `protect_shrink` 被写成 4 空格，导致 `filter` 映射解析失败；
- `config.yaml` 和 `config.example.yaml` 都会在启动时报 `ParserError`。

**修复**

- 统一为 2 空格缩进；
- 新增 `test_config.py`，把配置 YAML 可解析性纳入测试；
- 实测 `config.yaml` / `config.example.yaml` 均可正常加载。

**验证**

- 50 项单元测试通过；
- 使用环境变量中的真实 Key 跑通 50 条端到端；
- 第二次运行 28 条全部命中缓存，未重复调用 LLM。

---

### v0.11.2（2026-12-12）— 跨批去重、时区与长时间运行

**跨批次去重**

- 每批去重之外，增加本次运行结束后的全量去重；
- 相同股票代码集合跨批也只保留最高优先级；
- 去重结果继续写回 `llm_results`，重跑不会恢复。

**时区**

- `NewsItem.publish_datetime` 统一为 CST；
- JSONL 归档日、Excel 时间、报表日期使用同一时区口径。

**长时间运行**

- DedupEngine 增加别名索引回收：
  - canonical 淘汰时同步清理 hash/title 别名；
  - 避免实时模式内存随别名持续增长。

**空结果**

- JSONL 转换过滤后为空时，把旧 Excel 改名为 `.stale`；
- 不再让下游读到上一次的旧快照。

**测试**

- 新增跨批次去重测试；
- 49 项单元测试通过。

---

### v0.11.1（2026-12-12）— 防止小子集覆盖全量报表

**问题**

- `--reanalyze-hours 24 --limit 20` 等小窗口会用 20 条覆盖当天 2000 条 raw/processed；
- 这是历史数据丢失的直接原因之一。

**修复**

- 导出前比较新旧报表数据行数；
- 新文件行数更少时改存：
  ```text
  news_YYYYMMDD_raw_partial_HHMMSS.xlsx
  news_YYYYMMDD_processed_partial_HHMMSS.xlsx
  ```
- 原全量文件保持不变；
- 配置：
  ```yaml
  filter:
    protect_shrink: true
  ```

**测试**

- 新增 `test_smaller_report_does_not_overwrite_larger`；
- 48 项单元测试通过。

---

### v0.11.0（2026-12-12）— 全链路审计修复

**缓存与重试**

- `llm_results` 增加模型、prompt、截断参数的缓存指纹；
  - 换模型/改 prompt 后默认不复用旧结果；
  - 旧版缓存需显式设置 `allow_legacy_cache: true`。
- 补分析异常不再丢弃本批已成功结果。
- 顺序批次失败会计入 `missing`，不再虚报成功。
- 支持 `{"results": [...]}` / `{"data": [...]}` 包装结果。
- JSON 清洗遇到坏对象会跳过，不再让一个未转义引号毁掉整批。
- 内容缓存哈希改为完整正文 + 重要性。

**存储与实时**

- SQLite 写入失败抛 `StorageWriteError`，不再当作“已存在”而丢弃 JSONL。
- JSONL `update_item` 只更新折叠字段，不再整行覆盖 `raw_data`、利好、标签等。
- 去重预热补齐 folded/importance/related_stocks 等字段。
- 实时模式入口不再启动即退出。
- `--debug` 不再被 collector 初始化覆盖。

**Excel**

- 修复未上市/非主板删除计数混在一起的问题。
- 被占用时保留 `_locked_HHMMSS.xlsx` 降级保存。
- 分析完全失败时跳过导出，避免用本次子集覆盖当天完整报表。
- 导出文件名支持 `output.excel.filename`，日期统一 CST。

**配置与依赖**

- `config.yaml` 缺失时回退 `config.example.yaml` 并提示。
- 新增 `pytest.ini`，排除 annotation 脚本和手工源测试。
- `websockets` 下限改为 14.0。
- LLM Key 按 provider 解析，避免把 OpenAI Key 发到 DashScope。
- `fetch.timeout/max_retries/interval` 真正传入爬虫。

**测试**

- 47 项单元测试通过；
- 新增缓存指纹、补分析异常、字典包装、坏 JSON、JSONL 局部更新、Excel 删除计数测试。

---

### v0.10.8（2026-12-12）— 同批内利好组合硬去重

**问题**

- Prompt 只能软约束，Qwen3.7 Flash 仍会在一批内复用同一组受益公司；
- 新测试中 10 条有公司资讯，仍有 4 条是重复组合。

**实现**

- LLM 返回并完成单条清洗后，增加批次内去重：
  - 按股票代码集合分组；
  - 同一组出现次数达到 `min_repeat`；
  - 按“重要性高 → 评分高 → 发布时间早”排序；
  - 只保留 `max_keep` 条；
  - 其余 `benefit_stocks=[]`；
  - 打印 `[利好去重]` 日志。

**配置**

```yaml
llm:
  benefit_dedup:
    enabled: true
    min_repeat: 2
    max_keep: 1
    dry_run: false
    dedup_single: false
```

**边界**

- 只在同一批内去重，不做全库去重；
- 单只股票的连续公告默认不处理；
- 需要重新跑分析才能看到效果，历史结果不会自动重算。

**测试**

- 新增 `test_batch_dedup_keeps_highest_priority`；
- 9 项受益分析测试、20 项 Rubric、6 项 Excel、6 项交易日历通过。

---

### v0.10.7（2026-12-12）— Prompt 禁止跨资讯复用受益公司

**问题**

- Qwen3.7 Flash 对同主题资讯反复给同一组公司；
- 462 条含利好资讯中出现 80 组完全相同的代码集合；
- 典型：7 条 OpenAI 快讯都给了中科创达 + 金山办公。

**Prompt 调整**

- 明确逐条独立分析，禁止参考同批其他资讯结论；
- 禁止把上一条受益公司复制到下一条；
- 同一主题只有具备公司自身新增事实的资讯才能给对应公司；
- 主题型/间接型受益最多 3 家；
- reason 必须引用本条具体事实；
- 输出前增加重复代码、跨 id 复用自检。

**说明**

- 本次只改 prompt，未加代码级跨资讯去重；
- 需要用新一批资讯重新验证 Flash 的重复率。

---

### v0.10.6（2026-12-12）— Excel 被占用时自动改存

**问题**

- `PermissionError: news_YYYYMMDD_raw.xlsx`；
- Excel 打开目标文件时，openpyxl 直接保存会崩溃。

**修复**

- raw/processed 都改为原子保存：
  - 先写唯一临时文件；
  - `os.replace` 重试；
  - 目标仍被占用时改存：
    ```text
    news_YYYYMMDD_raw_locked_HHMMSS.xlsx
    ```
- 不再中断整个回填/导出流程。

**测试**

- 新增 `test_locked_report_falls_back_to_locked_name`；
- 6 项 Excel 导出测试通过。

---

### v0.10.5（2026-12-12）— 汇总/外国消息事件保护

**调整**

- 汇总类消息命中公司/监管事件时返回 2 星，不再一律 1 星；
- 外国行情 + 事件时返回 2 星；
- 新增汇总事件词：
  - 业绩、财报、评级、目标价、收购、合作、订单、合同、
    事故、立案、监管、缺陷、IPO、上市、回购、减持、增持、
    公告、政策、协议、签署、推出、季报、年报、中报。

**合并评估**

- 360 条已标注样本；
- TP 267 / FP 7 / FN 13 / TN 73；
- 精确率 97.4%，召回率 95.4%；
- 价格规则本身仍为 FP 0。

**测试**

- 20 项 Rubric 单元测试通过；
- 定稿样本 20/20；
- 旧测试集 12/20 完全一致、16/20 ±1。

---

### v0.10.4（2026-12-12）— 异动 + 业绩/指引按纯行情

**规则**

- 标题含“异动” + 涨跌幅；
- 标题含业绩/指引/营收/EPS/盈利等词；
- 且不含事故、立案、监管、缺陷、目标价、评级、调查、处罚等严重事件；
- 则判 1 星。

**不做例外**

- 异动 + 事故/立案/监管/缺陷/目标价/评级等 → 2 星或以上；
- 产品价格、行业指数价格、海外产品价格不适用。

**测试**

- 19 项 Rubric 单元测试通过；
- 定稿样本 20/20；
- 旧测试集 12/20 完全一致、16/20 ±1；
- 负例样本存在标注口径冲突，未将其直接计入总体准确率。

---

### v0.10.3（2026-12-12）— 补充监管/披露事件排除

**调整**

- 新增排除：
  - 监管函、监管、披露、关联交易；
- 避免“涨停 + 收监管函/未披露”类资讯被降为纯行情。

**测试**

- 16 项 Rubric 单元测试通过；
- 全库命中 399 → 398 条。

---

### v0.10.2（2026-12-12）— 样本驱动修正纯行情回退

**60 条抽样标注**

- 人工判定：
  - 54 条纯股票涨跌幅行情；
  - 6 条含事件/数据/观点。
- 原规则把 6 条非纯行情也降为 1 星：
  - FDA 缺陷；
  - 特斯拉交付数据；
  - 东京电子评级；
  - 维斯塔斯叶片事故；
  - 博通财报；
  - 油价因果。

**修复**

- `PURE_MARKET` 回退增加事件检查：
  - 命中行情词但同时有事件/说明 → 2 星，不再降 1 星；
- 补充 FDA、检查、缺陷、生产、交付、评级、事故、财报、油价等排除词；
- 移除过于宽泛的独立 `报` 行情词，避免“简报/报道”误判。

**测试**

- 15 项 Rubric 单元测试通过；
- 定稿样本 20/20；
- 旧测试集 12/20 完全一致、16/20 ±1；
- 60 条抽样：TP 54 / FP 0 / FN 0 / TN 6；
- 全库命中 399 条。

**说明**

- 60 条样本已人工标注，但全库 399 条未逐条复核；
- 历史数据库不会自动重算。

---

### v0.10.1（2026-12-12）— 涨跌幅规则增加事件排除词

**调整**

- 新增排除：
  - 财报、超预期、起诉、法庭、推出、局势、升级；
  - 协议、突破、供应、需求、数据、统计、报告；
  - 亿美元、亿元、投资、季报、年报、中报、快报。
- 避免把“行情快讯 + 一句公司/事件说明”的资讯降为纯行情。

**测试**

- 14 项 Rubric 单元测试通过；
- 定稿样本 20/20；
- 旧测试集 13/20 完全一致、16/20 ±1；
- 全库命中从 503 降到 412 条。

---

### v0.10.0（2026-12-12）— 涨跌幅规则覆盖所有股票市场

**调整**

- 纯涨跌幅规则不再只限 A 股；
- 覆盖：
  - A 股、港股、美股、中概股；
  - 股价、个股、ETF、股指期货；
  - 沪指、深证、创业板、科创板、沪深；
  - 恒生、道琼斯、纳斯达克。
- 仍排除：
  - 海外产品价格；
  - 工业品价格指数；
  - 访谈/观点/解读/预测；
  - 调研、榜单、复盘；
  - 上市/IPO/新股/中签/风险提示。

**测试**

- 14 项 Rubric 单元测试通过；
- 定稿样本 20/20；
- 旧测试集 13/20 完全一致、16/20 ±1；
- 全库扫描命中 503 条（自动分类，未逐条人工复核）。

---

### v0.9.9（2026-12-12）— 涨跌幅规则进一步收窄

**调整**

- 纯行情降级必须明确出现：
  - `A股` / `沪深` / `创业板` / `科创板`；
- 不再因为泛化的“个股”二字命中；
- 增加事件排除词：
  - 上市、IPO、新股、中签、提示、风险；
- 增加非行情排除词：
  - 调研、榜单、牛股、涨幅榜、复盘。

**测试**

- 13 项 Rubric 单元测试通过；
- 定稿样本 20/20；
- 旧测试集 13/20 完全一致、16/20 ±1；
- 全库扫描命中从 77 降至 55 条。

---

### v0.9.8（2026-12-12）— 收紧涨跌幅快讯识别

**回归测试发现**

- 初版规则会把“英伟达 B200 涨 28%”“工业品价格指数上涨 15.5%”等产业价格误降为 1 星；
- 已收紧为必须包含 A 股语境：
  - `A股` / `个股` / `沪深` / `创业板` / `科创板`；
- 访谈、观点、解读、预测不按纯行情处理；
- 行业价格、海外产品价格不按此条降级。

**测试**

- 13 项 Rubric 单元测试通过；
- 定稿复验样本 20/20 完全一致；
- 旧测试集 20 条中 13 条完全一致、16 条 ±1 内（剩余差异为既有规则问题）。

**说明**

- 数据库全量扫描 24,733 条，新规则命中 95 条；
- 未对 95 条逐条人工复核，仅抽查样本。

---

### v0.9.7（2026-12-12）— 交易时段涨跌幅快讯降为 1 星

**问题**

- 类似“A股存储芯片概念盘初走低，创益通跌超6%，微导纳米、诚邦股份、盛合晶微跌超5%”的快讯；
- 因正文出现“股份”等公司词，被误判为单个公司公告，给到 3 星；
- 实际只是交易时段价格变化，没有新增公告/政策/业绩事实。

**修复**

- `rubric_v1` 新增早期规则 `_is_intraday_price_move()`；
- 识别：
  - `涨/跌超 N%`、`涨停/跌停`；
  - 无公告、政策、合同、业绩、回购、增持、减持等新增事件；
- 命中直接返回：
  ```text
  1 星 / 个股涨跌幅快讯
  ```
- 保留例外：带“公告/业绩/合同/回购/政策”等真实事件的涨跌新闻仍按公司/行业规则评分。

**测试**

- 新增 2 个 Rubric 测试：
  - 纯涨跌幅快讯 → 1；
  - 带公司公告的涨跌幅新闻 → ≥3。

---

### v0.9.6（2026-12-12）— LLM 报表对齐 incomplete 样式

**调整**

- raw / processed 表头统一为：
  - `4472C4` 蓝底；
  - 白色粗体；
  - 微软雅黑；
  - 居中、自动换行；
- 全表增加细边框；
- 重要性单元格使用 `utils.importance.color()` 分级底色：
  - 1 星 `E2EFDA`
  - 2 星 `FFF2CC`
  - 3 星 `FFE699`
  - 4 星 `F8CBAD`
  - 5 星 `FFC7CE`
- 去掉 processed 原来的整行黄底，只填充重要性单元格；
- raw 表头从灰色改为与 incomplete 相同的蓝色。

**测试**

- `test_llm_style_matches_incomplete` 验证表头颜色、字体、重要性底色。

---

### v0.9.5（2026-12-11）— LLM 分析速度优化

**调整**

- `batch_size` 20 → 30；
- `concurrency` 3 → 8；
- `max_tokens` 12000 → 16000；
- 新增历史结果缓存：
  - 启动时加载 `llm_results_*.jsonl`；
  - 按资讯 `id` 命中，重复回填同一窗口时跳过 LLM；
- 缓存命中计入 `cache_hits`，不再发送。

**预期**

- 1320 条：由 66 批 / 3 并发，变为 44 批 / 8 并发；
- 理论等待轮次从约 22 轮降到约 6 轮；
- 重复回填时，已分析过的资讯直接复用结果。

**注意**

- 并发 8 需要账号有足够 RPM/TPM；
- 出现 429 时把 `concurrency` 降到 4；
- 出现 JSON 截断时把 `batch_size` 降到 20。

---

### v0.9.4（2026-12-11）— 金融/大市值过滤可配置并输出明细

**新增配置**

```yaml
filter:
  exclude_finance: true
  large_cap_threshold: 1000
  log_filtered_companies: true
```

- `exclude_finance: false`：保留金融类公司；
- `large_cap_threshold: 0`：关闭大市值过滤；
- `large_cap_threshold: 3000`：只排除 3000 亿以上；
- `log_filtered_companies: true`：打印公司级明细。

**修复**

- 金融过滤改为基于已经过上市/主板过滤的 `after_stock_type_filter`；
- `stats_out` 增加：
  - `finance_removed_companies`
  - `large_removed_companies`
  - `finance_removed_titles`
  - `large_removed_titles`

**日志示例**

```text
[过滤明细] 金融剔除 10 家: 中信证券(600030)×15、兴业银行(601166)×11...
[过滤明细] 大市值剔除 25 家(>1000亿): 比亚迪(002594)×8...
```

---

### v0.9.3（2026-12-09）— 移除 complete 分类，统一 LLM 文件名

**调整**

- `run_complete.py` 不再生成 `news_*_complete.xlsx`；
- complete 入口只生成：
  - `incomplete` 分类；
  - `significant` 分类；
  - `output/complete/raw/`、`output/complete/processed/` 下的 LLM 报表；
- `_export_excel()` 不再使用 `excel_cfg.filename`，改按数据日期生成：
  - `news_YYYYMMDD_raw.xlsx`
  - `news_YYYYMMDD_processed.xlsx`
- `jsonl_to_excel` 默认输出目录改为 `output/incomplete`，默认后缀 `_incomplete`。

**历史文件**

- 6 个 `news_*_complete.xlsx` 已移到 `output/backup/removed_complete/`；
- 历史 raw/processed 已按日期重命名：
  - `news_20261207_raw.xlsx` / `news_20261208_raw.xlsx` / `news_20261209_raw.xlsx`
  - `news_20261207_processed.xlsx` / `news_20261208_processed.xlsx` / `news_20261209_processed.xlsx`
- 同日期的旧版本移到 `output/backup/legacy_llm/`。

---

### v0.9.2（2026-12-09）— 分类文件名加后缀

**调整**

- `convert_jsonl_files()` 新增 `filename_suffix`；
- `SignalCollector.export_targets` 每个分类指定独立后缀：
  - `complete` → `_complete`
  - `incomplete` → `_incomplete`
  - `significant` → `_significant`
- 新文件名：
  - `news_YYYYMMDD_complete.xlsx`
  - `news_YYYYMMDD_incomplete.xlsx`
  - `news_YYYYMMDD_significant.xlsx`

**历史文件**

- 已重命名：
  - complete：6 个
  - incomplete：26 个
  - significant：7 个
- 三个目录不再存在无后缀的 `news_YYYYMMDD.xlsx`。

**测试**

- `test_excel_export.py` 改为验证 `news_20261207_incomplete.xlsx`。

---

### v0.9.1（2026-12-09）— 漏斗源码分析写入 README

**新增**

- README 增加漏斗统计的源码位置表；
- 标注 `scheduler.py`、`benefit_analyzer.py`、`excel_exporter.py` 的关键行；
- 补充抓取→去重→入库→LLM→Excel→产物的调用链；
- 逐项解释 `total_new`、`total_stored`、`sent`、`matched`、`with_benefit`、`removed_*`；
- 明确 `removed_unlisted` / `removed_non_main` 是股票数，不是资讯数；
- 说明回填模式不经过 `start_batch()`，因此不打印抓取/产物漏斗。

**文档**

- 更新 [README.md](README.md) 的“运行漏斗日志”章节。

---

### v0.9.0（2026-12-09）— 全链路漏斗日志

**新增**

- 抓取阶段：
  - 总接收、语言过滤、VIP/不可读、重要性过滤；
  - 重复折叠、多平台验证；
  - 轮询重复、去重通过、数据库已存在、实际新入库；
- LLM 阶段：
  - 候选、重要性过滤、缓存命中、发送；
  - 匹配、有公司、空结果、未匹配、补分析次数；
- Excel 阶段：
  - 输入、板块、无利好、未上市、非主板、金融、大市值、星级、重复、最终输出；
- 产物阶段：
  - complete / incomplete / significant 各自记录数和输出目录。

**统计修正**

- 新增 `total_repeat`、`total_existing`；
- `BenefitAnalyzer.last_stats` 暴露发送/匹配/空结果；
- `export_to_excel(stats_out=...)` 返回每层过滤数量。

---

### v0.8.9（2026-12-09）— 完全移除涨跌幅过滤

**问题**

- 导出时会按“近 5 日涨跌幅”排除股票；
- `get_recent_change()` 实际是 `random.seed(stock_code)` 生成的模拟值，不是真实行情；
- 例如山东黄金被模拟成 -24.23%，导致正常利好被误删。

**修复**

- 删除 `get_recent_change()`；
- 删除 `_filter_by_price_change()`；
- 删除 `_filter_benefit_stocks()` 中的涨跌幅规则；
- 新增测试：`600547` 不再因涨跌幅被排除。

---

### v0.8.8（2026-12-09）— LLM JSON 截断与抢救

**问题**

- 20 条/批时多次出现 `无法从 LLM 响应中解析 JSON`；
- 日志中的响应是未闭合的 ```json 代码块，说明输出被 `max_tokens=4000` 截断；
- 截断后整批结果丢失，触发 18/20 条补分析，补分析仍可能再次截断。

**修复**

- `llm.max_tokens` 从 4000 提升到 12000；
- `_extract_json` 支持未闭合 code fence；
- JSON 被截断时抢救已经完整的对象，不再整批丢弃；
- 保留缺失 id 补分析；仍缺失的条目记录日志。

**建议**

- 如果 20 条/批仍频繁截断，把 `batch_size` 调到 15；
- 不要同时大幅提高 `content_chars` 和 `batch_size`。

---

### v0.8.7（2026-12-08）— 无新增时说明跳过 LLM

**问题**

- 日志显示 `实际新入库: 0` 后，没有 LLM 分析提示；
- 原因是 `start_batch` 只在 `collected_items` 非空时调用分析，静默跳过。

**修复**

- 无新增时打印：
  ```text
  [利好分析] 本次实际新入库 0 条，跳过 LLM；
  如需分析历史窗口，请使用 --reanalyze-hours N
  ```
- 无新增时也说明跳过 LLM 报表；
- 回填 `--limit` 默认改为 `0`（不截断），显式正整数才限制条数。

---

### v0.8.6（2026-12-08）— LLM 输入输出落盘与缺失 id 补分析

**新增**

- `llm.results_dir`，默认 `./output/complete`；
- 每次分析写入：
  - `llm_payload_YYYYMMDD.jsonl`：实际发送给 LLM 的紧凑记录；
  - `llm_results_YYYYMMDD.jsonl`：LLM 返回的原始结果；
- LLM 漏回 id 时：
  - 只对缺失条目补分析一次；
  - 整批无结果时拆成两半重试；
  - 仍缺失则记录日志，导出时按空利好处理；
- 统计改为“发送 / 匹配 / 未匹配”，不再把返回条数当分析条数。

**说明**

- raw / processed 仍来自同一批分析结果，不重复调用 LLM；
- 结果文件是审计和断点排查用途，不参与 Excel 过滤。

---

### v0.8.5（2026-12-08）— 取消硬上限、自适应正文

**调整**

- `llm.max_analyze` 默认改为 `0`：不设硬上限，分析所有达到 `min_importance` 的资讯；
- 新增 `llm.content_chars`：
  - 4/5 星：800 字；
  - 3 星：400 字；
  - 1/2 星：200 字；
- 长文不再只取开头，改为“头 75% + 尾 25%”，降低政策/公告关键结论被截掉的风险；
- 传给 LLM 的每条资讯增加“重要性”字段；
- 日志打印候选数、重要性过滤数、缓存命中数、截断数。

**成本说明**

- 分析条数增加时，输入 token、调用次数和耗时近似线性增长；
- 不设上限不等于零成本，建议结合并发、限流和日预算使用。

---

### v0.8.4（2026-12-08）— 一次抓取多分类转化

**调整**

- 任一入口抓取都写全量 JSONL；
- `run_significant.py` 不再在入库前丢弃 <3 星，只在 significant 分类转化时过滤；
- `SignalCollector` 支持 `export_targets`，一次转换可输出多个分类：
  - `run_complete.py` → complete + incomplete + significant；
  - `run_incomplete.py` → incomplete + significant；
  - `run_significant.py` → incomplete + significant。
- 每个分类有独立目录、独立重要性列和独立星级门槛。

**验证**

- 三个入口均实际跑通，退出码 0；
- 12-07/12-08 转换结果：
  - complete：2212 条；
  - incomplete：2212 条；
  - significant：973 条。

---

### v0.8.3（2026-12-07）— 清理历史 canonical 异常

**清理内容**

- 12-05：删除 eastmoney 双 canonical，保留 `cls_2553829`；
- 12-06：删除 eastmoney 双 canonical，补入 `cls_2554128`；
- 11-22：补回 3 条 DB-only 记录，并合并 6 组 eastmoney/ths 同内容 canonical；
- 重新生成 11-22、12-05、12-06 的 complete/incomplete/significant Excel。

**结果**

- 上述日期 JSONL 与 DB 行数完全一致；
- 重复 `source+id` 为 0；
- 重复 `content_hash` 为 0；
- 清理前 DB/JSONL 均已备份。

**文档**

- 审计报告更新：`docs/pipeline-audit.md`。

---

### v0.8.2（2026-12-07）— JSONL 去重与新增审计修复

**审计发现**

- `news_20261204/05/06/07.jsonl` 存在同一 `source + id` 重复行；
- 根因：
  - DB 已存在时，JSONL 仍尝试追加；
  - JSONL 的 known-key 只按单个日期文件缓存，无法阻止同一 ID 落到另一日期；
  - 跨运行没有把已入库记录预热到去重引擎，导致同一报道被不同来源分别建立 canonical。

**修复**

- `JsonFileStorage` 增加全局 `source + id` 索引，跨日期文件也不能重复；
- `save()` 每次在文件锁内强制刷新当天 known keys；
- `SignalCollector.handle_message()` 改为 **DB 成功新增后才写 JSONL**，DB 已存在直接跳过；
- 启动时把最近 48 小时已入库记录预热到 `DedupEngine`（仅精确索引，避免 O(n²)），跨运行重复报道可折叠到既有 canonical。

**数据修复**

- 删除 JSONL 中 5 条重复 `source + id` 行（04/05/06/07 日）；
- 04/05/07 日 JSONL 行数与 DB 一致；06 日仍有 1 条历史性 DB/JSONL canonical 差异，已记录待后续清理。

---

### v0.8.1（2026-12-07）— 入口目录统一

**调整**

- 不再使用 `output/read` 和 `output/llm`；
- 三个入口分别输出到：
  - `run_complete.py` → `output/complete/`
  - `run_incomplete.py` → `output/incomplete/`
  - `run_significant.py` → `output/significant/`
- complete 的 LLM 报表放在：
  - `output/complete/raw/`
  - `output/complete/processed/`
- 已把现有 `output/read/` 内容迁移到 `output/complete/`；
- 已把 `output/llm/raw|processed` 迁移到 `output/complete/raw|processed`。

---

### v0.8.0（2026-12-07）— 按入口分目录、read 去频道、修复 Excel 占用

**按入口分目录**

- `run_complete.py` → `output/read/`
- `run_incomplete.py` → `output/incomplete/`
- `run_significant.py` → `output/significant/`
- `SignalCollector` 新增 `read_output_dir`，避免三个入口互相覆盖。

**表格格式**

- incomplete/significant 的按天 Excel 去掉“频道”列：
  ```text
  发布时间 | 来源 | 标题 | 内容 | 重要性 | URL
  ```
- LLM raw/processed 同样去掉“频道”，并把“利好”放到“重要性”右侧：
  ```text
  发布时间 | 来源 | 标题 | 内容 | 重要性 | 利好 | URL
  ```

**修复 Excel 被占用**

- `jsonl_to_excel` 改为先写唯一临时文件，再 `os.replace` 重试；
- 目标仍被 Excel 占用时，自动改存为：
  ```text
  news_YYYYMMDD_locked_HHMMSS.xlsx
  ```
- 单日文件转换失败不再阻塞其它日期。

---

### v0.7.9（2026-12-07）— 修复分目录导出的 Path 类型错误

**问题**

- 运行时：
  ```text
  [Excel导出] 生成报表失败: 'str' object has no attribute 'mkdir'
  ```
- `resolve_path()` 返回 `str`，调度器直接对它调用 `.mkdir()`。

**修复**

- `scheduler._export_excel()` 将 `processed_dir` / `raw_dir` 显式转成 `Path`；
- 已用临时目录验证 raw 文件可正常生成。

---

### v0.7.8（2026-12-07）— LLM 报表对齐 read 格式

**调整**

- raw / processed 两份 LLM 报表统一改为 read 的列结构：
  ```text
  发布时间 | 来源 | 频道 | 标题 | 内容 | 利好 | 重要性 | URL
  ```
- “利好”列紧跟在“内容”右侧；
- 发布时间改为精确到秒；
- 来源 `[M]`、频道、重要性、URL 与 read 保持一致；
- 未处理版仍然不做任何过滤，处理后版继续执行原规则。

**测试**

- `test_excel_export.py` 增加列顺序断言。

---

### v0.7.7（2026-12-07）— LLM 报表分目录

**调整**

- LLM 分析报表不再写到 `数据/`；
- 过滤后报表：`output/llm/processed/`；
- 未处理原始报表：`output/llm/raw/`；
- `config.yaml` / `config.example.yaml` 增加：
  ```yaml
  output_dir: "./output/llm/processed"
  raw_output_dir: "./output/llm/raw"
  ```
- `export_to_excel()` 支持独立的 `raw_output_path`；
- 两个目录在导出前自动创建。

**迁移**

- 现有 `数据/财经资讯_回填_20261207_2253.xlsx` 已移动到 `output/llm/processed/`。

---

### v0.7.6（2026-12-07）— 未处理/处理后双报表

**新增**

- `utils/excel_exporter.py` 支持同时输出：
  - `财经资讯_*.xlsx`：规则过滤后的报表；
  - `财经资讯_*_未处理.xlsx`：LLM 原始分析结果；
- 未处理版在过滤前写入，保留所有 LLM 条目和原始利好公司；
- 处理后版继续执行原有板块、上市状态、金融、大市值、星级、重复过滤；
- 回填报表也生成 `财经资讯_回填_*_未处理.xlsx`。

**测试**

- `test_excel_export.py`：原始报表写入、条目数、sheet 名，通过。

---

### v0.7.5（2026-12-07）— Qwen 批量分析降低延迟

**原因**

- 平均延迟在 22:00 达到 19848ms；
- Qwen4-35B-A3B **默认开启 thinking**，批量 JSON 抽取产生额外思考 token；
- 原实现每批 15 条、串行请求，45 批需要排队等待。

**优化**

- `extra_body.enable_thinking=false`：关闭思考模式；
- `batch_size` 15 → 20；
- `concurrency=3`：最多 3 批并行；
- `max_tokens` 8000 → 4000；
- `BenefitAnalyzer` 支持并发批处理，结果统一清洗后回填。

**质量取舍**

- 关闭 thinking 可显著降低延迟，但复杂政策/产业链分析质量可能下降；
- 如果发现分析变浅，可改回 `enable_thinking: true` 并降低并发。

---

### v0.7.4（2026-12-07）— run_complete 回填入口

**新增**

- `run_complete.py --reanalyze-hours N`：
  - 不重新抓取；
  - 从 `data/news.db` 读取最近 N 小时资讯；
  - 重新跑 Qwen 财经分析；
  - 导出 `数据/财经资讯_回填_YYYYMMDD_HHMM.xlsx`；
- `--limit` 控制最多读取条数（默认 1000）。

**用途**

- 上一轮抓取成功、但 LLM 因缺 `openai` 或 Key 失败时，补分析已入库资讯；
- 不改原 JSONL/DB 数据，只新增回填报表。

---

### v0.7.3（2026-12-07）— 补充 openai SDK

**问题**

- Qwen4 分析时报：
  ```text
  需要安装 openai 库: pip install openai
  ```
- 15 个批次全部失败，最终分析 0 条，报表无数据。

**修复**

- 在 `.venv` 安装 `openai`（3.65.0）；
- `requirements.txt` 增加 `openai>=1.0.0`；
- 验证 `LLMClient(provider="openai")` 可正常构造客户端。

**注意**

- 安装依赖后仍需设置 `DASHSCOPE_API_KEY`；
- 本次未做真实 Qwen API 调用（当前环境没有 Key）。

---

### v0.7.2（2026-12-07）— Qwen4-35B-A3B + 财经分析 prompt overlay

**模型接入**

- `config.yaml` / `config.example.yaml` 默认改为：
  - provider: `openai`
  - base_url: `https://dashscope.aliyuncs.com/compatible-mode/v1`
  - model: `qwen4-35b-a3b`
- 新增 `resolve_api_key()`，支持：
  - `LLM_API_KEY`
  - `DASHSCOPE_API_KEY`
  - `OPENAI_API_KEY`
  - `ANTHROPIC_API_KEY`
- 不再强制把 Qwen 的 Key 叫成 `ANTHROPIC_API_KEY`。

**财经分析 prompt overlay**

- 新增 `prompts/finance_news_analyst.md`：
  - 政策 → 行业 → 公司传导链；
  - 只推荐主营业务直接相关的 A 股；
  - 事实/预期/传闻分级；
  - 严格 JSON schema。
- `BenefitAnalyzer` 启动时加载该 prompt，与内置系统提示词叠加。

**JSON 清洗**

- LLM 返回的受益公司会二次校验：
  - 6 位 A 股代码；
  - 公司名和理由非空；
  - score 必须在 1–5；
  - 去重，最多 5 家；
  - 非法项直接丢弃。

**测试**

- `test_benefit_analyzer.py`：prompt 加载、非法项清洗、Key 优先级，3 项通过。

---

### v0.7.1（2026-12-06）— 官方休市日历半自动检查

**借鉴峰谷时插件的做法**

- 内置官方节假日表；
- 每天最多检查一次官方页面；
- 只提示“新年度已发布”，不自动改写内置表；
- 检查失败静默，不影响抓取。

**实现**

- `utils/exchange_calendar.py`
  - `check_official_update()` 抓取上交所休市安排页面；
  - `parse_latest_year()` 提取最新年度；
  - `check_official_update_cached()` 24h 缓存到 `output/.calendar_check.json`；
  - 支持 `python -m utils.exchange_calendar --no-cache` 手动检查。
- `scheduler.start_batch()` 启动时异步检查，发现新年度时打印警告。

**边界**

- 只检查上交所官网；深交所/证监会作为人工核对来源；
- 官方页面结构变化时检查会失败，但内置表继续工作；
- 不自动解析/写入日期，避免远程页面错误直接影响交易日判断。

---

### v0.7.0（2026-12-06）— 接入交易所/法定节假日日历

**改动**

- 新增 `utils/exchange_calendar.py`
  - 2026 年采用上交所 2026 年休市安排（上证公告〔2025〕45号）；
  - 2027 年交易所年度安排尚未发布，先用国务院办公厅 2027 年安排，标记 `provisional`；
  - 周末始终非交易日；调休上班的周末不算交易日。
- `scheduler._get_batch_window()` 将官方非交易日集合传给 `calc_batch_window()`；
- 长假后窗口自动回退到上一个真实交易日；假期当天窗口终点延伸到当前时刻；
- 新增 `test_exchange_calendar.py`，覆盖国庆、春节、长假后首日、假期当天窗口。

**验证**

- 2026-10-01 非交易日；
- 2026-10-08 的上一交易日为 2026-09-30；
- 2027-02-08 春节非交易日；
- 5 项测试全部通过。

---

### v0.6.9（2026-12-06）— README 对齐 Rubric v1.0

**修正**

- README 的重要性说明从旧“源字段映射”改为 Rubric v1.0 的类型 5 档；
- 替换旧“金十/财联社”等级表为：
  - 5 国家政策 / 4 行业相关 / 3 单个公司公告 / 2 稍微有新内容 / 1 废话汇总外国假设；
- 补充优先级 `5 > 4 > 3 > 2 > 1`；
- 更新 `importance_reason` 示例为 Rubric 判定依据；
- 修正重要性过滤说明为 `--min-importance` / `importance_floor`。

**说明**

- 本次仅文档对齐，不改变代码行为；
- 对应提交 `bd65798` 的 README 修正。

---

### v0.6.8（2026-12-06）— 修复 JSONL 并发写坏与 UTF-8 读取失败

**问题**

- 批量运行时 `output/news/news_20261204.jsonl` 出现：
  - `WinError 5 / Permission denied`：临时文件替换被占用；
  - UTF-8 解码失败：文件尾部残留 `\x9f` 半行；
- 随后东方财富、格隆汇、同花顺、证券时报和 JSONL→Excel 转换全部被同一坏文件拖失败。

**原因**

- 多个进程/重复运行可能同时改写同一个 JSONL；
- `update_item` 使用固定 `.tmp` 文件名，替换无重试；
- 行尾 `\r` 与 `\n` 混用，反复改写后产生空行，最终尾部截断。

**修复**

- `JsonFileStorage` 增加跨进程文件锁（Windows `msvcrt` / 非 Windows `fcntl`）；
- 增加进程内 `threading.RLock`；
- 临时文件改为 `news_YYYYMMDD.jsonl.<pid>.<uuid>.tmp`；
- `os.replace` 增加重试，减少杀毒/索引/Excel 占用导致的瞬时失败；
- 读写统一按 `\n` 处理，写入时去掉行尾 `\r`，避免空行累积；
- 备份并修复 `news_20261204.jsonl`，删除尾部残留半行。

**验证**

- `news_20261204.jsonl` 修复后 1934 条记录，无 UTF-8 错误；
- 重新运行 `run_incomplete.py` 无 `Permission/JSON` 错误；
- `output/read/news_20261206.xlsx` 已恢复 1～5 星。

---

### v0.6.7（2026-12-06）— 抓取入库统一用 Rubric v1.0 重算

**问题**

- 最新抓取结果只出现“2/3/4 星”，没有 1 星和 5 星；
- 原因是爬虫仍使用 `utils/importance.py` 的旧源字段映射：
  - 各源 `0/1` 多数映射到 2 星，没有 1 星；
  - 只有极少数 `important=3/4` 或 `level=4` 才到 5 星；
  - 结果自然集中在 2/3/4。

**修复**

- `scheduler.handle_message()` 在清洗后、语言过滤/入库前统一调用 `utils/rubric_v1.classify()`；
- 用最终 Rubric v1.0 重算 `item.importance` 和 `importance_reason`；
- 旧源字段映射仍保留，但不再作为最终等级。

**验证**

- 对最近 24 小时 610 条数据重算，分布为：
  - 1 星 205 / 2 星 180 / 3 星 153 / 4 星 53 / 5 星 19；
- 说明 1～5 星均能正常产生。

---

### v0.6.6（2026-12-06）— complete 去掉重要性、强制 LLM

**改动**

- `run_complete.py`
  - 设置 `with_importance=False`：`output/read` 不再输出“重要性”列；
  - 强制 `benefit_analysis.mode="llm"`；
  - 移除 `--rules` / `--llm` 参数，complete 入口不再支持规则分析；
  - 设置 `allow_rules_fallback=False`：LLM 失败时不回退规则模式。
- `scheduler.py`
  - 新增 `allow_rules_fallback` 开关；
  - LLM 失败且不允许回退时记录错误，不执行规则分析。

**入口状态**

| 入口 | 分析方式 | 重要性列 |
|---|---|---|
| `run_complete.py` | **仅 LLM** | **不输出** |
| `run_incomplete.py` | 不做利好分析 | 输出 |
| `run_significant.py` | 不做利好分析 | 输出（>=3 星） |

**说明**

- complete 需要配置 `ANTHROPIC_API_KEY`；
- 未配置或 LLM 调用失败时，complete 不会退回规则分析；
- 重要性字段仍由爬虫写入 DB/JSONL，但 complete 的 Excel 不再展示。

---

### v0.6.5（2026-12-06）— run 入口三分化

**新增**

- 新增 `run_significant.py`
  - 只保留重要性 **>=3 星** 的资讯；
  - 3 星以下在入库/去重前丢弃；
  - 不做利好分析，但保留重要性列；
  - `--min-importance 3/4/5` 可调门槛。

**修改**

- `run_incomplete.py` 恢复重要性分级：
  - `with_importance=True`；
  - `output/read/*.xlsx` 重新包含“重要性”列。
- `scheduler.py`
  - 新增 `importance_floor`、`with_importance`；
  - 新增统计 `total_filtered_importance`；
  - 日志输出“重要性过滤: N 条（保留 ≥3 星）”。
- `utils/jsonl_to_excel.py`
  - `convert_jsonl_files(..., min_importance=1)`；
  - significant 版本只把 >= 门槛的记录写入 read Excel。

**三个入口**

| 入口 | 抓取 | 利好分析 | 重要性列 | 重要性过滤 |
|---|---|---|---|---|
| `run_complete.py` | ✓ | ✓ | ✓ | 不过滤 |
| `run_incomplete.py` | ✓ | ✗ | ✓ | 不过滤 |
| `run_significant.py` | ✓ | ✗ | ✓ | 丢弃 <3 星 |

---

### v0.6.4（2026-12-06）— Rubric v1.0 定稿

**定稿结果**

- 本周复验清洗版 n=20；
- W002～W020 共 19 条保留原人工复验；
- W021（11 月中国大宗商品价格指数同比上涨 15.5%）人工复核 4；
- **20/20 自动与人工一致**，±1 100%；
- 人工/自动分布：1 星 6 / 2 星 2 / 3 星 6 / 4 星 5 / 5 星 1。

**定稿**

- `docs/importance-rubric.md` 升为 **v1.0（定稿）**；
- 标注程序关闭，不再产生校准/复验样本；
- 新增 `annotation/finalize_rubric.py`，校验 20/20 并生成：
  - `annotation/复验样本_20261206_定稿版.xlsx`
  - `annotation/packages/复验样本_20261206_定稿版.zip`
  - `annotation/reports/敲定报告_20261206.md`
  - `annotation/reports/敲定数据_20261206.json`
- 后续只修 `rubric_v1` 实现，不回改 Rubric 文本。

**保留边界**

- 规则引擎是关键词/结构近似，不是语义模型；
- 外国小国/龙头/重大表态仍需人工判断；
- 新来源的付费墙形态可能需要补过滤规则。

---

### v0.6.3（2026-12-06）— 本周复验收口、CLS 付费类型过滤

**复验结果**

- 本周原样本 20 条：W001 为财联社 `type=20072` VIP 专享/付费文章，人工未评级，需过滤；
- 其余 19 条人工复验：
  - W011 全球大型养老金减持美国资产：人工 4（大型机构资金流）；
  - W016 阿曼海域油轮遭袭：人工 2（局部/小型冲突，无主权重大表态）；
  - W018 英伟达 B200 租赁价格上涨 28%：人工 4（行业龙头价格变化）；
  - 按这 3 条修正 `rubric_v1` 后，19 条自动等级与人工全部一致。

**过滤**

- `utils/content_filter.py` 新增财联社特殊 `type` 识别：
  - 20013/20015/20021/20022/20023/20026/20072/20087/20091 按专题/付费内容过滤；
- W001（type=20072）、此前 T015（type=20026）均能命中。

**清洗版**

- 新增 `annotation/clean_week_sample.py`
  - 删除 W001；
  - 保留 W002～W020 的 19 条人工复验；
  - 补 W021（11 月中国大宗商品价格指数同比上涨 15.5%）；
  - 按 v0.6.3 重算自动等级。
- 输出 `annotation/复验样本_20261206_清洗版.xlsx` 和 `annotation/packages/复验样本_20261206_清洗版.zip`；
- 19 条已复验全部一致；W021 待复核。

**说明**

- W021 是替换样本，人工复核列为空；
- 过滤发生在抓取/入库前，VIP 文章不进入重要性评分。

---

### v0.6.2（2026-12-06）— 7 条裁决落地、VIP 过滤、本周复验样本

**裁决落地**

- 国家级部委的全国性政策/配额/反倾销 → **5**；纯工作会/扩大会议 → **2**；
- 行业相关：行业政策/规则/供需/价格/地方政策 → **4**；单公司非龙头 → **3**；龙头明确改变行业 → **4**；
- 外国小国、持续战争无新升级 → **1**；新政策/新升级/直接影响中国资产 → **4/5**；
- 券商预测重大政策 → **1**；只有官方政策文件 → **5**；
- 地方行业政策 → **4**；地方数据/统计 → **2**；
- VIP/付费/不可读 → 抓取阶段直接过滤，不进入评分。

**代码**

- 新增 `utils/content_filter.py`
  - 识别 raw_data 的 `vip/lock` 字段、标题/正文的 VIP/付费/解锁标记、URL 付费路径、空内容；
- `scheduler.handle_message()` 在去重/入库前过滤；
- 新增统计 `VIP/不可读过滤`，本轮采集过滤 **193 条**。

**本周复验样本**

- 新增 `annotation/make_week_sample.py`
  - 范围：2026-11-30～2026-12-06；
  - 排除此前 300 条标注样本和旧测试集 URL；
  - VIP/不可读先过滤；
  - 按类型分层随机 5 类各 4 条；
  - seed=20261209；
- 输出 `annotation/复验样本_20261206.xlsx` 和 `annotation/packages/复验样本_20261206.zip`；
- 自动初判分布：1 星 7 / 2 星 3 / 3 星 6 / 4 星 3 / 5 星 1；
- 覆盖 5 个日期、6 个来源。

**说明**

- 本周样本是复验集，不是人工 gold；人工复核列留空；
- `utils/importance.py` 仍是旧映射；新规则由 `utils/rubric_v1.py` 初判。

---

### v0.6.1（2026-12-06）— 冲突裁决、Rubric 冻结、n=20 测试集

**裁决**

- 冲突 1：国家级部委发布的全国性行业政策 → **5 国家政策**；
- 冲突 2～6：按 `docs/rubric-conflicts.md` 的建议默认执行：
  - 央行日常操作 → 2；降准降息/利率调整 → 5；
  - 行业例行数据/综述/论坛 → 2；行业政策/规则/供需/价格/地方政策 → 4；
  - 外国普通消息/评论 → 1；外国公司公告 → 3；外国国家政策/战争/制裁/全球系统性 → 4/5；
  - 纯汇总/重复旧闻 → 1；首次披露国家政策 → 5、行业政策 → 4、公司公告 → 3；
  - 公司项目/扩产 → 3；只有明确改变全行业供需/价格/规则 → 4；
  - 官方预测/点阵图属于政策决议 → 4/5；券商/媒体预测 → 1。

**冻结**

- `docs/importance-rubric.md` 更新为 **v0.6.1（已冻结）**；
- **终止标注程序**：不再发校准包、不再改标注口径；
- 后续如改规则，走新版本，不回改本轮。

**测试集**

- 新增 `utils/rubric_v1.py`：按类型 5 档规则实现规则初判；
- 新增 `annotation/make_rubric_test.py`：
  - 随机抽 20 条，seed=20261208；
  - 排除第一轮 280 条 + 第二轮 20 条，共 300 条；
  - 输出 `annotation/测试集_20261206.xlsx` 和 `annotation/packages/测试集_20261206.zip`；
- 自动初判分布：1 星 5 / 2 星 4 / 3 星 6 / 4 星 3 / 5 星 2；
- 自动等级只是规则初判，测试表保留“人工复核”列供查验。

**说明**

- `utils/importance.py` 仍是旧映射；`utils/rubric_v1.py` 是冻结 Rubric 的规则初判，两者不要混用；
- 本轮测试集用于检查规则命中/边界，不代表最终准确率。

**清理**

- 删除已终止校准路线的样本、A/B 包、争议包、规则包、一致性评估脚本和报告，共 54 个文件/目录；
- 仅保留 n=20 测试集、`make_rubric_test.py`、测试报告和 `annotation/README.md`；
- 删除前备份到本地临时目录（不随项目发布）。

**人工复验（2026-12-06）**

- 自动 vs 人工：完全一致 8/20，±1 65%，加权 kappa 0.069；
- 暴露 7 类 Rubric 边界（国家部委政策、行业龙头、外国小国/持续战争、券商预测政策、国家工作会议、地方政策 vs 数据、VIP 不可读）；
- 结论：**不能敲定**，详见 `annotation/reports/复验报告_20261206.md`。

---

### v0.6.0（2026-12-06）— 类型 5 档 Rubric + 第二轮校准

**背景**

第一轮校准 kappa 0.051，说明“按影响强度”的旧 Rubric 在两位标注员之间无法稳定执行。规则所有者改为按“信息类型”分档：

- 5 国家政策 / 4 行业相关 / 3 单个公司公告 / 2 稍微有新内容 / 1 废话·汇总·外国大部分·假设；
- 优先级 5>4>3>2>1，重叠取最高；
- “汇总里包含国家政策”按 5，不按 1。

**改动**

- 重写 `docs/importance-rubric.md`
  - 五档定义、优先级、1/2/3/4/5 边界；
  - 外国消息、汇总/假设、行业例行数据、地方政策的处理；
  - 与当前代码的关系：代码仍是旧映射，标注以新 Rubric 为准。
- 新增 `annotation/annotator_guide_v2.html`
  - 类型 5 档规则、易错边界、五项字段、示例、FAQ；
- 新增 `annotation/build_calibration2.py`
  - 排除第一轮 280 条样本；
  - 5 个类型各 4 条：国家政策/行业/单公司/低信息/一般新内容；
  - 按日期轮转 + 来源去重，20 条覆盖 18 个日期；
  - 生成 A/B 两份 `第二轮校准_20261206_*.xlsx`。
- 新增 `annotation/make_calibration2_packages.py`
  - `标注员A_第二轮校准_20261206.zip`
  - `标注员B_第二轮校准_20261206.zip`
  - 每包只含 v2 指导书、20 条空白样本、快速开始。

**说明**

- 本轮是**第二轮独立校准**，不是争议复盘；
- 样本已排除第一轮全部 280 条，避免与 dev/test 重叠；
- 代码侧 `utils/importance.py` 尚未切换到类型 5 档，先校准标注标准，再改评分。

**定稿前审查（2026-12-06）**

- 发现 6 处实质冲突：国家级行业政策、央行日常操作、行业例行数据/论坛、外国例外、汇总含更高类型、公司项目是否升 4；
- 记录在 `docs/rubric-conflicts.md`；
- 因此 **Rubric 尚未定稿**，不终止标注程序，也不跑 n=20 测试集；
- 待规则所有者确认默认裁决后再冻结并发测试集。

---

### v0.5.3（2026-12-06）— 第一轮校准复盘与指导书修订

**背景**

两位标注员完成第 1 阶段 20 条校准后，一致性远低于门槛：

- 完全一致 10.0%（2/20）；
- ±1 星 55.0%；
- 二次加权 kappa **0.051**（目标 ≥0.65）。

**主要偏差**

- A：1 星滥用（11/20）；把官方例行数据、派息公告、项目进展、外交部例行回应都打成 1 星。
- B：3/4 星滥用（17/20 ≥3 星）；把 `official/quantified`、券商预测、官员一句评论直接打到 3/4 星；多条备注写“存疑/非官方/一家之言”，等级仍是 4 星。
- A 使用了 `行业分析`、`地方性行业政策` 等不在下拉列表里的主要理由；B 把例行数据、基建进展、论坛都写成 `行业政策`。

**改动**

- 新增 `annotation/reports/calibration_adjudication_20261206.md`
  - 20 条逐条对比 A/B，并给出“建议 gold（待讨论）”和理由；
  - 系统性偏差总结。
- `annotation/reports/calibration_adjudication_20261206.csv`
  - 同内容的 CSV，便于开会逐条过。
- `annotation/annotator_guide.html`
  - 新增 `4.1.1 第一阶段校准暴露的高频误判` 表：纯行情→1、官方例行数据→2、券商预测/官员评论→2、地方行业政策/单公司重大→3、地缘表态→3；
  - 增加三个硬约束：标记不能单独升级；备注写“存疑”不能仍是 4 星；例行数据/基建/论坛不要选“行业政策”。
- `annotation/README.md`
  - 记录第一轮结果，明确“不能进入第 2 阶段”。
- 新增 `annotation/packages/争议校准包_20261206.zip`
  - 18 条有分歧样本（大分歧 9 条）；
  - 含 A/B 等级、理由、标记、备注，以及“讨论后等级/理由/结论”三列；
  - 附新口径草案、待确认边界和 45 分钟会议流程。
- 新增 `annotation/reports/争议汇总_20261206.xlsx` / `.csv` / `.md`
  - 18 条争议样本汇总到一张总表；
  - 含方向、分歧幅度、待讨论焦点、A/B 理由与备注；
  - 统计：B 高于 A 17 条，A 高于 B 1 条。
- 新增 `annotation/packages/规则校准包_20261206.zip`
  - 按“类型 5 档规则”仍有冲突的 8 条待定样本（S0002/S0007/S0008/S0013/S0015/S0016/S0017/S0019）；
  - 4 个全局问题 + 候选 1/候选 2 + 你的选择列；
  - 另外 10 条已能判定的样本放在“已明确”页对照。
- 重新生成 6 个阶段指导包。

**结论**

第 1 阶段未通过，**暂缓第 2 阶段**。先开对齐会，修订边界后做第二轮校准；第二轮通过 kappa/±1 门槛后再发第 2 阶段。

---

### v0.5.2（2026-12-06）— 人工标注工作包

**背景**

Rubric 已定稿，但规则是否“基本有效”必须用人工判断校准。现有两个可以独立标注的人，因此先建立 annotation-first 工作包，而不是继续拍脑袋加关键词。

**改动**

- 新增 `annotation/build_sample.py`
  - 核心集 240 条：按 `source × 时间分段` 分层，段内按日期轮转抽取；
  - 时间分段 P1（08-31～09-30）、P2（10 月）、P3（11 月）、P4（12 月）；
  - 校准 20 + 开发 160 + 留出 60；
  - 额外富集 40 条：12 条 4 星候选、12 条 3 星候选、8 条噪音/汇总、8 条政策关键词，只用于错误分析；
  - 固定 seed，可复现；生成 A/B 两份同序 Excel + metadata + manifest。
- 新增 `annotation/README.md`
  - 标注流程、字段、flags、验收线、时间分散说明；
  - 明确“时间分层随机减少抽样方差/盲区，但不直接减少标注者随机误差”。
- 新增 `annotation/evaluate.py`
  - 二次加权 kappa、完全一致率、±1 一致率、混淆矩阵；
  - 分源/分时间段一致性；
  - 与现有 `importance` 的平均绝对差；
  - 输出分歧 CSV，供仲裁。
- 新增 `annotation/annotator_guide.html` + `annotation/make_staged_packages.py`
  - 生成 6 个按阶段拆分的指导包（A/B × 校准/正式/最后一批）；
  - 第 1 阶段 20 条、第 2 阶段 200 条、第 3 阶段 60 条，避免 test 提前暴露；
  - 每个包只含指导书、本阶段样本、快速开始；不含 metadata/脚本/历史 importance；
  - 280 条整包保留在 `packages/_full_20261206/` 仅作内部备份。
- 生成样本
  - `sample_20261206_A.xlsx` / `_B.xlsx`：共 280 条，前 20 条为黄色校准集；每条带可点击“原文链接”；
  - `metadata_20261206.csv`：含 split、source、period、current_importance、[M] 等，不发给标注员；
  - `manifest_20261206.json`：seed、数量、分布。

**样本分布**

- 总 280 条；core 240（校准 20 / 开发 160 / 留出 60），enrich 40；
- 6 个源 core 各 40 条；总样本 41～54 条/源；
- 覆盖 26 个有数据的日期，4 个时间分段分别 66 / 70 / 68 / 76 条；
- 当前 importance 分布：2 星 239、3 星 28、4 星 13；富集集专门补了 4/3/噪音/政策边界。

**说明**

- 本版只生成标注工具和样本，不改评分行为；
- 标注完成后再用 kappa/混淆矩阵决定 Rubric v1 的规则与阈值；
- enrich 集不用于准确率估计，准确率只看 core 的 dev/test。

---

### v0.5.1（2026-12-06）— 重要性分级 Rubric

**背景**

v0.5.0 只做到“标签统一 + 映射可审计”，但 1～5 星到底按什么标准判定，仍散落在代码映射和口头说明里。用户追问“5 级刻度写成明确 rubric 了吗”，答案是：此前没有。

**改动**

- 新增 `docs/importance-rubric.md`
  - 五个判断维度：影响范围、影响强度、主体级别、信息增量、可验证性；
  - 1～5 级逐级定义：典型触发、例子、不足以评到该级的情况；
  - 决策树：全局/系统性→5、行业/龙头→4、单公司重大/数据超预期→3、例行→2、低信息→1；
  - 升降级规则：官方/多平台/首次披露可提高置信度；“最新/刚刚/重磅”不能单独升级；
  - 明确当前代码只是近似实现，不能把当前星级直接当 rubric 结论；
  - 快速校验清单和示例对照。
- `utils/importance.py` 顶部注明：当前函数是源字段映射 + 有限关键词，完整 rubric 见文档。
- README 增加 Rubric 入口。

**说明**

- 本版只补规范，不改变任何评分行为；
- 当前代码仍未评估影响范围/强度/信息增量/可验证性，`[M]` 也未参与评分；
- 下一步（v0.6.0）才是按 rubric 引入实体/影响/增量特征或 LLM 评分。

---

### v0.5.0（2026-12-06）— 重要性等级可审计化

**背景**

重要性等级原先只是各源 `_map_importance()` 的硬编码映射，存在三个问题：

1. 没有判定依据，`NewsItem` 只有等级数字，事后无法解释“为什么是 3 星”；
2. `utils/jsonl_to_excel.py` 的标签是旧的三级刻度：`1="非常重要"、3="次要"`，颜色也是反的（1 红、3 绿），与 1 普通～5 超级的五级定义冲突；
3. 各源映射散落在六个爬虫里，默认值都是 2，`LOW=1` 没有任何赋值入口。

**改动**

- 新增 `utils/importance.py`
  - 统一 `LABELS` / `COLORS`：1 普通、2 一般、3 重要、4 重大、5 超级；
  - 六个源各一个评分函数：`score_jin10` / `score_cls` / `score_eastmoney` / `score_gelonghui` / `score_ths` / `score_stcn`；
  - 返回 `ImportanceDecision(level, reason)`，reason 包含“源 + 字段 + 原始值 + 映射结果”，关键词命中和 `is_top/is_red` 也写进 reason；
  - 保留原有等级行为，只把隐含规则显式化。
- `models/news_item.py`
  - 新增 `importance_reason: str` 字段，随 `to_dict()` 写入 JSONL。
- 六个爬虫
  - 删除各自的 `_map_importance` / `_level_to_int`，改调 `utils.importance`；
  - `NewsItem` 构造时写入 `importance_reason`；
  - HTML 兜底条目也标注“无原生等级 → 2星（一般）”。
- `utils/jsonl_to_excel.py`
  - `format_importance()` 改用统一标签；
  - 颜色改为低等级绿、高等级红（1 绿 → 5 红）。
- `utils/excel_exporter.py`
  - `_importance_label()` 改用统一标签，避免两套标签漂移。
- `storage/sqlite_storage.py`
  - `news` 表新增 `importance_reason` 字段，带自动迁移；
  - `save()` / `update_fold()` 写入、`query_recent()` 返回该字段。
- `query_db.py`
  - 新增 `--reason`，在每条新闻下打印重要性判定依据。
- `utils/backfill_importance.py`
  - 新增历史数据回填工具：只补 `importance_reason`，不改变历史等级；
  - 重算等级与历史值不一致时，在 reason 末尾注明“历史等级/重算等级，保留原值”。
- `test_importance.py`
  - 新增 9 项无网络单测，覆盖标签/颜色、六源映射、布尔/字母/关键词分支。

**验证**

- 24 条规则自测全部通过（金十 0-3、财联社数字/字母 + is_top、东财关键词、格隆汇、同花顺布尔、证券时报 isRed/isTop/关键词）。
- 回填前 3027 条窗口 JSONL 逐条按 raw_data 重算：3026 条与历史等级一致；仅 1 条财联社 `level="B"` 历史记录保留旧值 2（新规则为 3），属于旧版本遗留，未改历史值。
- Excel 标签/颜色测试：1～5 分别输出“普通/一般/重要/重大/超级”，填充色从绿到红。
- SQLite 迁移测试：实际库已新增 `importance_reason` 列；临时库 save/query 往返可读回 reason。
- 数据回填：窗口内 3039 条 JSONL、3038 条 DB 记录已补齐依据；回填后 JSONL 仍为 0 坏行、0 重复 ID。

**说明**

- 本次只回填了 2026-12-04～12-06 窗口；更早归档仍为空，可按需运行 `python -m utils.backfill_importance --apply`（默认全量，建议先 `--dates` 预览）。
- 新抓取/新入库的记录会自动带依据；`query_db --reason` 对空值显示“（历史记录无）”。

---

### v0.4.1（2026-12-06）— 输出窗口化、统计口径与 JSONL 修复

**背景**

周末抓取后，控制台显示“新增”上千条，但 `output/read` 里只有当天一个 Excel、几十到一百多条。排查发现三个独立问题：

1. `scheduler._convert_jsonl_to_excel()` 写死 `only_latest=True`，只转最新一个 JSONL；
2. 各源日志把“抓取到”当成“新增”，跨运行已存在的稿子也被重复计数；
3. `news_20261205.jsonl` 中一条 CLS 记录因内容含 U+2028，被 `splitlines()` 拆成 6 行，导致 6 条记录解析失败。

**改动**

- `utils/jsonl_to_excel.py`
  - `convert_jsonl_files()` 新增 `dates`、`start_ts`、`end_ts` 参数；
  - 只转换窗口日期命中的 JSONL，并按发布时间过滤窗口内记录；
  - 返回 `details`，逐文件打印转换条数。
- `scheduler.py`
  - `_convert_jsonl_to_excel(cfg, start_time, end_time)` 按 `iter_window_days()` 计算窗口日期；
  - 尊重 `output.jsonl_to_excel.only_latest`，默认改为 `false`；
  - 各源日志改为“抓取到 N 条 / 通过去重 M 条 / 实际新入库 K 条”；
  - 新增 `total_stored` 统计，只有真正写入 DB/JSONL 的条目才计入。
- `config.yaml`
  - `output.jsonl_to_excel.only_latest: false`。
- `storage/json_storage.py`
  - 新增 `_dumps_line()`，把 U+2028/U+2029 转义为 `\u2028/\u2029`；
  - 读写 JSONL 一律只按 `\n` 切分，不再使用 `splitlines()`。
- `utils/dedupe_jsonl.py`、`utils/jsonl_to_excel.py`
  - 同步改为只按 `\n` 切分。
- 数据修复
  - 修复 `news_20261205.jsonl`：把被拆开的 1 条记录拼回，删除 4 条重复残片；
  - 全量重跑 `python -m utils.dedupe_jsonl --apply`，清理各文件内的重复行。

**验证**

- 3 个窗口文件转换结果：`20261204 -> 1934`、`20261205 -> 949`、`20261206 -> 144`，共 3027 条。
- 全部 JSONL 扫描：`TOTAL_BAD 0`，三个窗口文件均 0 重复 ID。
- U+2028 往返测试：一条记录始终只占一行，折叠信息连续更新两次仍可正常解析。
- 第三次重跑：总接收 4016 条、去重通过 2655 条、实际新入库 1 条，证明“去重通过”不再等于“新增”。

**遗留**

- DB 中 2026-12-06 为 143 条，JSONL 为 144 条：1 条东财记录因源站时间被改写，DB 记在 12-05、JSONL 落在 12-06；不影响本次窗口总量，后续可通过“JSONL 全局按 source+id 去重”收口。

---

### v0.4.0（2026-12-06）— 抓取链路修复

**背景**

周末窗口（周五 15:00 → 周日当前时刻）跑完后，金十只有 21～25 条实时增量，周五完全没有金十/财联社/格隆汇数据。日志中出现 `flash_20261205.js` 404。

**根因**

1. 金十 `flash_YYYYMMDD.js` 不是“当天未归档”，而是该地址对所有日期都 404；旧逻辑第一天 404 就 `break`，整段历史回补被放弃。
2. 财联社 `_fetch_roll()` 把 `last_time` 秒级游标乘了 1000 当毫秒，接口忽略游标，每页返回同样的最新 50 条。
3. 格隆汇 `popular` 接口忽略 `page`/`liveId`，每页返回同样的最新 50 条。
4. `batch.max_pages=20` 对金十（21 条/页）只能回溯约 420 条，周末窗口需要 60～85 页。

**改动**

- `spiders/jin10.py`
  - 删除 `flash_YYYYMMDD.js` 逐日文件逻辑；
  - 新增 `FLASH_API_URL = https://flash-api.jin10.com/get_flash_list`，用 `max_time` 游标向过去翻页（每页 21 条）；
  - 404/403/429/5xx/超时只跳过当前页，保留已抓部分；
  - 历史回补后再合并一次 `flash_newest.js`，按 ID 去重；
  - 只有历史侧完全为空时才退化到基类最新页，并记录原因。
- `spiders/cls.py`
  - `last_time` 改为秒级，并减 1 秒避免重复返回游标条目；
  - 增加“游标未前进则停止”的保护，避免重复翻页。
- `spiders/gelonghui.py`
  - 历史回补改用 `all/lives` 频道 + `liveId` 游标；
  - 增加“liveId 未前进则停止”的保护。
- `config.yaml` / `scheduler.py`
  - `batch.max_pages` 从 20 提升到 120；
  - 支持 `sources.<name>.max_pages` 单独覆盖。
- `utils/logger.py` / `scheduler.py`
  - 控制台日志加完整日期；
  - 每条资讯发布时间从 `HH:MM:SS` 改为 `MM-DD HH:MM:SS`；
  - 批量启动打印“窗口覆盖日期”，每个源打印实际抓取起止时间。

**验证**

窗口 `2026-12-04 15:00 ~ 2026-12-06 09:57`：

| 数据源 | 结果 |
|--------|------|
| 金十 | 68 页，窗口内 1373 条（周五 827 条） |
| 财联社 | 501 条（周五 268 条） |
| 格隆汇 | 727 条（周五 385 条） |

周五 JSONL 六个源齐全：`jin10 696 / cls 291 / eastmoney 380 / gelonghui 217 / ths 278 / stcn 72`。

---

### v0.3.2（2026-12-01）— 抓取时间范围文档化

**改动**

- README 新增 `## 抓取时间范围`：
  - 周二～周五：前一日 15:00 → 当日 09:30；
  - 周一：上周五 15:00 → 周一 09:30；
  - 周六/周日：上周五 15:00 → 当前运行时刻；
  - 给出 2026-12-01 的窗口示例；
  - 说明工作日 09:30 后运行会截断、未接入节假日历、实时模式没有窗口；
  - 说明 `dedup.fold.window_hours=48` 与抓取窗口无关。
- 配置说明补充 `batch.close_time` / `batch.open_time` / `batch.max_pages`。

**说明**

本版只改文档，不改抓取逻辑；当时 `max_pages` 仍为 20，金十仍走按日文件，因此后续在 v0.4.0 暴露了实际抓取缺口。

---

### v0.3.1（2026-11-23）— 归档去重与历史清洗

**改动**

- 新增 `utils/dedupe_jsonl.py`：按 `(source, id)` 去重，保留折叠信息更完整的那条。
- 交接记录：历史归档清理 34067 行重复；备份曾保存为 `news_backup_20261123.zip`。
- 所有 JSONL 归档当时校验为按 source+id 唯一。

**说明**

该工具只做“同日文件内/全目录”的 source+id 去重，不修复被拆行的 JSON；U+2028 拆行问题在 v0.4.1 才定位并修复。

---

### v0.3.0（2026-11-23）— 多平台折叠与“多平台验证[M]”

**背景**

同一篇报道常被多家平台转发/改写，旧逻辑按内容哈希去重，既漏折叠又容易把模板化标题误合并。

**改动**

- `utils/dedup.py` 重写：
  - `normalize_text()`：全角转半角、去来源/日期前缀、去标点；
  - 字符二元组 Jaccard 相似度；
  - 数字集合包含关系校验，避免“11月22日汇总/11月23日汇总”“PMI 48.7/51.2”误合并；
  - `DedupEngine.check(item)` 返回 canonical；
  - `last_repeat` 区分“轮询重复”与“跨平台重复”。
- `models/news_item.py`
  - 新增 `folded_sources`、`folded_count`、`is_multi_source`、`platforms`、`platform_count`、`multi_source_tag`。
- `scheduler.py`
  - 新增 `_fold_duplicate()` / `_persist_fold()`；
  - 统计 `total_duplicates` / `total_multi_source`；
  - 首次达到多平台时打印 `[多平台验证] [M] 来源A + 来源B: 标题`。
- 存储
  - SQLite 自动迁移 `folded_sources` / `folded_count` / `is_multi`，新增 `update_fold()`；
  - JSONL 新增 `update_item()`，定位目标行后原子替换整个文件；
  - JSONL 增加 `(source, id)` 同日文件内的跨运行去重（跨天文件的全局去重在 v0.4.1 作为遗留项记录）。
- 输出
  - `utils/excel_exporter.py` 固定 7 列：时间 / 来源 / 多平台验证 / 重要性 / 标题 / 利好公司 / 原文链接；
  - 来源列显示 `[M]`，修复超链接列错位；
  - `query_db.py` 来源显示 `[M]`；
  - `config.yaml` 新增 `dedup.fold` 配置块。

**验证**

- 同稿跨平台折叠后只保留一条主记录，`folded_sources` 可回溯原文；
- 多平台报道在 Excel / query_db 中均显示 `[M]`。

---

### v0.2.0（2026-11-23）— 路径迁移与可移植性

**背景**

项目从桌面移动后，PyCharm SDK、venv 控制台脚本、配置/数据库/日志/Excel 路径仍指向旧位置。

**改动**

- `utils/config.py`
  - 新增 `PROJECT_ROOT`；
  - 新增 `resolve_path()`，所有相对路径统一按项目根目录解析；
  - `load_config()` 的相对路径也按项目根目录解析。
- `scheduler.py`
  - 数据库、日志、JSONL、Excel、JSONL 转 Excel 的路径全部走 `resolve_path()`。
- 环境
  - PyCharm SDK 指回新 venv；
  - `.venv` 的 pip/httpx/idna/normalizer/websockets 控制台脚本 shim 重新生成；
  - `pyvenv.cfg` 命令行更新；
  - `.idea/workspace.xml` 最近打开路径更新；
  - PyCharm SDK 配置备份为 `jdk.table.xml.bak-20261123`。

**验证**

- 从不同工作目录启动，数据库/日志/JSONL/Excel 均写到项目自身目录；
- `run_complete.py` / `run_incomplete.py` 的 PyCharm 运行配置可用。

---

### v0.1.1（2026-10-31）— 双入口拆分与“仅抓取版”

**改动**

- 删除 `run.py`，只保留：
  - `run_complete.py`：抓取 + 利好分析 + `数据/财经资讯_*.xlsx`；
  - `run_incomplete.py`：仅抓取，不调用 LLM，不生成利好报表。
- `utils/jsonl_to_excel.py`
  - `create_excel_from_news(..., include_importance=True)`；
  - `convert_jsonl_files(..., include_importance=True)`；
  - CLI 新增 `--no-importance`。
- `scheduler.py`
  - `start_batch(with_analysis)`，`with_analysis=False` 时跳过分析和利好报表；
  - JSONL 转 Excel 传 `include_importance=self.with_analysis`。
- README 入口表改为两行；`.idea/workspace.xml` 增加 `run_complete` / `run_incomplete` 配置；清理 `run.cpython-314.pyc`。

**验证**

- 全局搜索无 `run.py` 引用；
- 两个入口 `--help` 正常；
- 所有 `.py` 可编译。

---

### v0.1.0（2026-08-31）— 六源采集 MVP

**范围**

- 6 个数据源：金十、财联社、东方财富、格隆汇、同花顺、证券时报。
- 统一 `NewsItem` 模型与 `BaseSpider` 基类。
- `SignalCollector` 批量/实时两种模式。
- SQLite + 按天 JSONL 双存储。
- 5 级重要性映射与控制台高亮。
- 基础去重（内容哈希）与语言过滤（仅中文）。

**说明**

该版本以“能抓、能存、能查”为目标；多平台折叠、归档去重、路径可移植性分别在 v0.3.x / v0.2.0 补齐。

---

## 四、当前数据快照

截至 2026-12-06 10:19（`run_incomplete.py` 最近一次运行 + 依据回填后）：

| 日期 | JSONL | `output/read` Excel | 说明 |
|------|-------|---------------------|------|
| 2026-12-04 | 1934 | 1934 | 周五 15:00 之后，6 个源齐全，含 `[M]` |
| 2026-12-05 | 949 | 949 | 周六 |
| 2026-12-06 | 156 | 156 | 周日 00:00～10:04 |
| 合计 | 3039 | 3039 | 窗口 `12-04 15:00 ~ 12-06 10:04` |

校验：

- 3 个窗口 JSONL：0 坏行、0 重复 `(source, id)`，且 `importance_reason` 已回填；
- `run_incomplete.py` 未调用 LLM，未产生 API 费用；
- `run_complete.py` 本次未实跑（LLM 成本考虑），其 Excel 仅比 incomplete 多“重要性”列，转换逻辑共用。

---

## 五、遗留问题与下一版候选

### P0（影响口径/可用性）

- **周五白天缺口**：周末窗口从周五 15:00 起，周五 09:30～15:00 按设计不在窗口内。若需要“完整周五”，需新增窗口模式或调整 `batch.close_time`。
- **完整版未实跑**：`run_complete.py` 的 LLM 分析 + 利好报表链路本版未验证；建议先用 `--rules` 跑一次。

### P1（数据质量）

- **东财跨天时间漂移**：同一 `source+id` 在 DB 与 JSONL 可能落在不同日期（当前 1 条）；候选方案是 JSONL 全局按 `source+id` 去重，或在保存时固定首次 `publish_time`。
- **节假日历**：目前只按周一～周五判断交易日，长假后窗口起点可能落在非交易日。

### P2（可维护性）

- README 的“项目结构”仍是早期版本，未列出 `utils/trading_calendar.py`、`utils/llm_client.py`、`utils/benefit_analyzer.py`、`utils/excel_exporter.py` 等。
- `batch.page_size` 仍在配置中但调度器未使用（各源分页大小由接口决定）。
- WebSocket 实时链路（金十 `wss://ws.jin10.com/`）本版未做端到端验证。

---

## 六、下一版建议

若继续迭代，建议版本号：

- **v0.6.2**：根据 n=20 测试集修正 `rubric_v1` 的误判，补规则单测；
- **v0.7.0**：按冻结后的 Rubric 改造评分代码（或 LLM 评分），并补齐 README 项目结构与样例数据说明；
- **v1.0.0**：接入信号分析、股票关联、评分与回测后，再作为完整交易信号系统发布。
