# 股票交易信号捕捉系统 - 财经讯息收集模块

以各大主流财经媒体为信源的实时财经讯息采集系统，用于后续交易信号的捕捉与分析。

> 当前版本：**v0.14.1**（2026-12-15）。完整的构筑/优化记录见 [CHANGELOG.md](CHANGELOG.md)，重要性分级标准见 [docs/importance-rubric.md](docs/importance-rubric.md)（v3.0：信息权重 W 唯一主判定）；v2.0 归档 [docs/importance-rubric-v2.0.md](docs/importance-rubric-v2.0.md)。复验说明见 [annotation/README.md](annotation/README.md)，离线评测见 [analysis/rubric_eval/README.md](analysis/rubric_eval/README.md)。

> 长期维护先读 [docs/core-bible.md](docs/core-bible.md)：铁律、坑位清单、性能账本、发布流程。
> 文件归属/清理记录：[docs/workspace-inventory.md](docs/workspace-inventory.md)（v0.14.1）。

## 功能特性

- **6 大主流财经信源**：金十数据、财联社、东方财富、格隆汇、同花顺、证券时报
- **实时推送**：金十数据支持 WebSocket 实时推送（秒级延迟）
- **多模式抓取**：HTTP 接口轮询 + WebSocket 推送 + HTML 兜底
- **统一数据模型**：所有信源归一化为 `NewsItem` 结构
- **多平台折叠[M]**：同一报道被不同平台重复收录时，折叠到首次收录的那条上，并标注"多平台验证[M]"
- **多重存储**：SQLite 数据库 + JSON 行文件（按天归档）
- **VIP/不可读过滤**：抓取阶段剔除付费、会员专享、登录后可见和空内容
- **交易所休市日历**：按上交所/国务院官方安排处理法定节假日，批量窗口自动跨过长假
- **Qwen 财经分析**：run_complete 使用 Qwen4-35B-A3B + 财经分析 prompt overlay（可关闭 thinking、并行批处理）
- **双报表输出**：同时保留 LLM 未处理原始结果与规则过滤后的报表
- **重要性分级（Rubric v3.0）**：**信息权重 W 是唯一主判定**——W0→1星、W1→2星、W2→3星、W3→4星、W4→5星；RED 独立红旗（`importance=0`，单列置前，不压星级）。新 canonical 先全量评 W，再映射 importance、筛选、排序；旧 v1.5/v2.0 规则只在 W 不可用时 fallback。
- **重要性可审计**：每条记录带 `importance_reason`、`importance_band`、`info_weight*`（W 档/分/理由），可从 SQLite、JSONL、Excel 回溯。
- **重要性 Rubric**：v3.0 标准见 `docs/importance-rubric.md`（v2.0/v1.1 已归档）；W 规则与证据见 `docs/information-weight-system.md`。
- **旧语义校准已归档**：`importance_rubric.semantic` 不再加载；`utils/rubric_v1.py` 只作 W 失败 fallback（标 `LEGACY`）。
- **长期信息权重（已升为重要性主 rubric）**：政治经济学主干 × 巴菲特/芒格/林奇/达利欧四镜；60条人工复核 v0.2 完全一致37/60、±1档57/60；语义学生未过门槛，线上 W 仍用 qwen4-max + v0.2 prompt。见 `docs/information-weight-system.md`。
- **异步架构**：基于 asyncio / httpx，高并发低资源占用

## 项目结构

```
stock-signal-system/
├── config.example.yaml     # 配置模板（config.yaml 含密钥，本地忽略）
├── requirements.txt         # Python 依赖
├── CHANGELOG.md             # 版本与构筑优化记录
├── docs/
│   ├── importance-rubric.md           # 当前 Rubric v3.0（W 唯一主判定）
│   ├── importance-rubric-v2.0.md      # v2.0 归档
│   ├── importance-rubric-v1.1.md      # v1.1 归档
│   ├── information-weight-system.md   # W 规则、实验与 §23 对接
│   ├── core-bible.md                  # 铁律/坑位/发布流程
│   └── rubric-review-20261215.md      # v2.0 决策记录
├── annotation/              # v1.1 历史人工复验成果（非当前评测）
├── analysis/
│   ├── rubric_eval/         # 重要性 v1.5/v2.0 历史评测
│   └── info_weight/         # W 人类复核、300教师标签、语义学生实验
├── prompts/                 # LLM 分析 prompt（财经分析 overlay）
├── run_complete.py          # 完整版：抓取 + W rubric + LLM 利好分析 + 报表
├── run_incomplete.py        # 仅抓取；W rubric 标重要性
├── run_significant.py       # 只保留 >=3 星（即 W≥W2）
├── run_today_window.py      # 今日窗口
├── scheduler.py             # 核心调度器（含 W-rubric 判定）
├── models/
│   └── news_item.py         # 统一消息模型（含 importance_band/W 字段）
├── spiders/
│   └── ...                 # 6 大信源（金十/财联社/东方财富/格隆汇/同花顺/证券时报）
├── storage/
│   ├── sqlite_storage.py   # SQLite 存储
│   └── json_storage.py     # JSON 文件存储
├── utils/
│   ├── importance_rubric.py  # W→importance 映射、RED排序
│   ├── information_weight.py # W prompt/公式/闸门
│   ├── information_weight_shadow.py # W 评分器（兼容旧类名）
│   ├── rubric_v1.py          # 旧 v1.5 规则（仅 W 失败 fallback）
│   ├── dedup.py              # 去重/多平台折叠引擎
│   └── ...                   # 其余抓取/过滤/存储/日历工具
├── scripts/                # 定时清理脚本
├── data/                   # SQLite 数据库（news.db 等运行数据，忽略）
├── logs/                   # 日志与旧日志归档（忽略）
└── output/
    ├── news/               # JSONL 归档（全量）
    ├── incomplete/         # 全量/分类 Excel（含重要性列）
    ├── significant/        # importance >=3 的 Excel
    └── complete/
        ├── raw/            # LLM 未处理结果
        └── processed/      # LLM 过滤后结果
```

## 快速开始

### 1. 安装依赖

```bash
cd %FIN_WORKSPACE%\交易
copy config.example.yaml config.yaml   # Windows
# cp config.example.yaml config.yaml   # Linux/macOS
pip install -r requirements.txt
```

### 2. 测试数据源

```bash
# 测试单个数据源
python test_sources.py jin10    # 金十数据
python test_sources.py cls      # 财联社
python test_sources.py eastmoney # 东方财富

# 查看所有可用源
python test_sources.py
```

### 3. 启动系统

```bash
# 完整流程：抓取 + LLM 分析 + 生成报表（不输出重要性列）
python run_complete.py

# 仅抓取：只存原始数据，不做利好分析、不生成利好报表
python run_incomplete.py

# 重要资讯：JSONL 全量，significant 分类只保留 3/4/5 星
python run_significant.py

# 调试模式（更详细日志）
python run_complete.py --debug
```

三个入口的差别：

| 入口 | 抓取 | 利好分析 | LLM 报表 | 按天 Excel 分类 | JSONL |
|------|------|---------|------------------|-------------------|--------|
| `run_complete.py` | ✓ | ✓（仅 LLM） | ✓ | incomplete + significant | 全量 |
| `run_incomplete.py` | ✓ | ✗ | ✗ | incomplete + significant | 全量 |
| `run_significant.py` | ✓ | ✗ | ✗ | incomplete + significant | 全量 |

`run_significant.py --min-importance 4` 只影响 significant 分类，incomplete 仍保留全量。

> `run_complete.py` 强制使用 LLM 分析，不启用规则回退；请先配置 `DASHSCOPE_API_KEY`（也支持 `LLM_API_KEY` / `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`）。

### 回填分析

如果上一轮抓取成功但 LLM 分析失败（例如缺 `openai`/Key），可以直接从数据库回填，不用重新抓取：

```bash
python run_complete.py --reanalyze-hours 96 --limit 0
```

- 读取最近 96 小时数据库资讯；
- 重新跑 Qwen 分析；
- 输出 `output/complete/processed/news_YYYYMMDD_processed.xlsx`；
- 不重新抓取、不改变原 JSONL/DB 数据。

> `run_complete.py` 正常模式只分析**本次新入库**资讯。如果日志显示“实际新入库 0”，会跳过 LLM 并提示；要分析窗口内已有资讯，请使用上面的 `--reanalyze-hours`。

### 双报表输出

每次生成 LLM 报表时，会分别输出到两个子目录：

```text
output/complete/processed/news_20261207_processed.xlsx  # 规则过滤后的报表
output/complete/raw/news_20261207_raw.xlsx              # LLM 原始分析结果
```

- 未处理版：所有 LLM 分析条目，保留原始利好公司，不做板块/市值/星级/重复过滤；
- 处理后版：继续执行原有过滤规则，只保留最终可交易标的；
- 回填报表同样分别生成 `processed/news_YYYYMMDD_processed.xlsx` 和 `raw/news_YYYYMMDD_raw.xlsx`。

两份报表的列格式与按天 Excel 一致，去掉“频道”，并在“重要性”右侧新增“利好”列：

```text
发布时间 | 来源 | 标题 | 内容 | 重要性 | 利好 | URL
```

样式也与 incomplete 报表一致：

- 表头：`4472C4` 蓝底、白色粗体、微软雅黑、居中；
- 全表细边框、自动换行；
- 重要性单元格使用 `utils.importance.color` 分级底色；
- URL 保持超链接样式；
- 不再整行黄底，只填充重要性单元格。

### Qwen4-35B-A3B + 财经分析 prompt

`config.yaml` 默认使用阿里云百炼的 Qwen4-35B-A3B：

```yaml
llm:
  provider: "openai"
  base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1"
  model: "qwen4-35b-a3b"
  api_key: ""
```

```powershell
$env:DASHSCOPE_API_KEY = "你的百炼 Key"
```

财经分析指令在 [prompts/finance_news_analyst.md](prompts/finance_news_analyst.md)：

- 政策 → 行业 → 公司传导链；
- 只推荐主营业务直接相关的 A 股；
- 明确区分事实、预期和传闻；
- 严格 JSON 输出；
- 代码、名称、评分由 `BenefitAnalyzer` 二次校验，非法项丢弃。

### 延迟优化

Qwen4-35B-A3B **默认开启 thinking**，批量 JSON 抽取会明显变慢。默认配置已关闭：

```yaml
llm:
  batch_size: 30
  concurrency: 8
  max_tokens: 16000
  max_analyze: 0          # 0=不设上限
  results_dir: "./output/complete"
  content_chars:
    high: 800             # 4/5 星
    normal: 400           # 3 星
    low: 200              # 1/2 星
  extra_body:
    enable_thinking: false
```

- `batch_size`：每批资讯条数，30 条减少请求次数；
- `concurrency`：同时请求的批次数，8 表示最多 8 批并行；
- `max_analyze: 0`：分析所有达到 `min_importance` 的资讯；token 成本和耗时随条数近似线性增长；
- `content_chars`：按重要性自适应保留正文，高重要性保留更多，长文保留头+尾，避免只传 200 字导致依据不足；
- `results_dir`：保存 `llm_payload_YYYYMMDD.jsonl`（实际发送内容）和 `llm_results_YYYYMMDD.jsonl`（LLM 返回），支持审计和断点排查；
- `enable_thinking: false`：关闭思考，显著降低延迟；如果发现复杂政策分析质量下降，可改回 `true` 并降低 `concurrency`；
- 实际并发不要超过 Qwen 账号的 RPM/TPM 限额。

LLM 漏回某些 `id` 时，会对缺失部分补分析一次；整批无结果时再拆半重试。仍缺失的条目会记录日志，并以空利好结果继续导出。

`max_tokens: 16000` 是为每批 30 条、每条最多 5 家公司的 JSON 预留的输出空间。若持续出现 JSON 截断，可把 `batch_size` 降到 20 或 15。

启动时会加载 `results_dir/llm_results_*.jsonl`，按资讯 `id` 命中历史结果；重复回填同一窗口时基本不再调用 LLM。并发 8 需要账号有相应 RPM/TPM 配额，遇到 429 时把 `concurrency` 降到 4。

### 4. 查询数据
```bash
# 查看最近24小时新闻
python query_db.py

# 查看最近6小时的重要新闻（重要性>=3）
python query_db.py --hours 6 --importance 3

# 只看财联社的
python query_db.py --source cls

# 查看数据库统计
python query_db.py --stats
```

## 重要性复验集

Rubric v1.0 已定稿，人工标注/校准路线已关闭。当前保留本周 n=20 复验定稿版：

- `annotation/复验样本_20261206_定稿版.xlsx`
- `annotation/packages/复验样本_20261206_定稿版.zip`

查验方式：打开 Excel，对照标题/正文/原文链接，看“自动等级 / 规则 / 判定理由”，在“人工复核(1-5)”和“复核意见”填写你的判断。自动等级是 `utils/rubric_v1.py` 的规则初判，不是人工 gold。

重新生成复验样本：

```bash
python annotation/make_week_sample.py

# 清洗版（删 W001、补 W021）
python annotation/clean_week_sample.py

# 定稿（校验 20/20，生成定稿版）
python annotation/finalize_rubric.py
```

详见 [annotation/README.md](annotation/README.md)。

## 配置说明

编辑 `config.yaml` 可以调整：

- **数据库路径**：`database.path`
- **抓取频率**：`fetch.interval`、各源单独的 `interval`
- **抓取时间窗口**：`batch.close_time`（收盘）/ `batch.open_time`（开盘）/ `batch.max_pages`（单源翻页上限）
- **去重参数**：`dedup.window_size`
- **多平台折叠**：`dedup.fold.enabled` / `dedup.fold.title_threshold` / `dedup.fold.content_threshold` / `dedup.fold.window_hours`
- **数据源开关**：`sources.<name>.enabled`
- **重要性过滤**：`run_significant.py` 的 `--min-importance` / `importance_floor`（默认只保留 ≥3 星）
- **输出方式**：`output.console` / `output.database` / `output.json_file`

## 抓取时间范围

### 批量模式（`run_mode: batch`，当前默认）

窗口不是固定时长，而是"上一交易日收盘 ~ 今日开盘"，由 `utils/trading_calendar.py` 的 `calc_batch_window()` 计算（见 `scheduler.py` 的 `_get_batch_window()`）：

| 运行日 | 抓取窗口 |
|--------|----------|
| 周二 ~ 周五 | 前一日 15:00 ~ 当日 09:30 |
| 周一 | 上周五 15:00 ~ 周一 09:30 |
| 周六、周日 | 上周五 15:00 ~ **当前运行时刻**（覆盖整个周末） |

示例：2026-12-01（周二）07:07 运行，窗口为

```
2026-11-30 15:00:00  ~  2026-12-01 09:30:00
```

- 收盘 / 开盘时间：`config.yaml` → `batch.close_time` / `batch.open_time`
- 单源翻页上限：`batch.max_pages`（默认 **120** 页），也可用 `sources.<name>.max_pages` 单独覆盖。各源抓到窗口起点后会提前结束，不会真的翻满；金十 21 条/页、财联社 50 条/页、格隆汇 15 条/页
- 金十历史数据：`flash_YYYYMMDD.js` 这个按天归档文件**已经失效**（实测当天和历史日都返回 404），现在改用 `flash-api.jin10.com/get_flash_list` 的 `max_time` 游标逐页回补；某一页失败只跳过该页，已抓到的部分保留

> **注意**
> 1. 工作日 09:30 之后运行，窗口终点仍是当日 09:30，开盘后的新闻不会被本次批量任务收录（批量版设计为开盘前运行）。
> 2. 已接入交易所/国务院法定节假日休市安排；长假后窗口会自动回退到上一个真实交易日。2027 年交易所年度安排尚未发布时，先用国务院办公厅 2027 年安排作 provisional 兜底。
> 3. 如果某个源明显缺数据，先看该源日志里的"回补完成：N 页，窗口内 M 条，起止时间"。页数打满 `max_pages` 且起点没到窗口开始，说明还需要调大该源的 `max_pages`。

### 交易日历来源

`utils/exchange_calendar.py` 按以下优先级维护休市日：

1. 上交所「年度休市安排」：<https://www.sse.com.cn/disclosure/dealinstruc/closed/>
2. 深交所通知公告：<https://www.szse.cn/disclosure/notice/general/index.html>
3. 交易所尚未发布下一年度安排时，用国务院办公厅年度节假日安排兜底，并标记 `provisional`。

周末始终休市；调休上班的周六/周日不视为交易日。2027 年交易所公告发布后，替换 `exchange_calendar.py` 中的 provisional 表即可。

调度器每天最多检查一次交易所官方页面：

- 发现新年度已发布但内置表未覆盖时，只打印警告，不自动改表；
- 检查结果缓存到 `output/.calendar_check.json`，失败也不阻塞抓取；
- 也可手动检查：

```bash
python -m utils.exchange_calendar --no-cache
```

### 按天 Excel 输出

批量模式现在只把**窗口覆盖日期**的 JSONL 转成 Excel，而不是只转"最新一天"：

- 同一次抓取可以同时生成多个分类：
  - `run_complete.py` → `incomplete` + `significant`
  - `run_incomplete.py` → `incomplete` + `significant`
  - `run_significant.py` → `incomplete` + `significant`
- JSONL 始终保存全量，分类只发生在 JSONL→Excel 阶段。
- 控制项：`output.jsonl_to_excel.only_latest`（默认 `false`）；调度器还会按窗口日期（如周五、周六、周日）再过滤，不会重转整个归档目录。
- 列结构：`发布时间 | 来源 | 标题 | 内容 | 重要性 | URL`，不再输出“频道”。
- 每个文件的转换条数会打印在 `[JSONL转换]` 日志里，例如 `news_20261204.jsonl -> 1934 条`。
- 各源日志里的"抓取完成"现在分成两个数：**抓取到 N 条**（含重复、跨自然日）与**过滤/去重后新增 M 条**（真正入库）。之前显示 200+ 但 Excel 只有几十条，就是因为旧逻辑把"抓取到"当成了"新增"，且只转换了最新那一个文件。
- **文件名带分类后缀**：
  - `news_YYYYMMDD_incomplete.xlsx`
  - `news_YYYYMMDD_significant.xlsx`
- **同一天多次运行**：同一分类文件名固定，后一次运行覆盖前一次，所以当天只保留最新快照；JSONL/数据库仍是累计追加，12 点的文件会包含 9 点已抓到的内容（同一窗口的超集），不会因为覆盖 Excel 而丢掉 9 点的数据。
- **窗口内历史日**：周五、周六各保留一套带后缀的文件，不会因为"当天只留最新"而把历史日一起截掉。

### 导出过滤开关

金融/大市值过滤可通过 `filter` 配置切换：

```yaml
filter:
  exclude_finance: false      # false=保留金融类；true=剔除
  large_cap_threshold: 3000   # 亿元；0=关闭大市值过滤
  log_filtered_companies: true
```

- 当前默认值仍是：`exclude_finance: true`、`large_cap_threshold: 1000`；上面的示例是建议的宽松配置；
- `exclude_finance: false`：银行、券商、保险不再被剔除；
- `large_cap_threshold: 0`：完全关闭大市值过滤；
- `large_cap_threshold: 3000`：只剔除 3000 亿以上超大盘；
- `log_filtered_companies: true`：日志打印被剔除的公司及次数：
  ```text
  [过滤明细] 金融剔除 10 家: 中信证券(600030)×15、兴业银行(601166)×11...
  [过滤明细] 大市值剔除 25 家(>3000亿): 比亚迪(002594)×8...
  ```

`removed_finance` / `removed_large_cap` 只统计“整条被删”的资讯；  
`finance_removed_companies` / `large_removed_companies` 记录从混合列表中被剔除的公司。

### 运行漏斗日志

每次运行会按阶段打印 `[漏斗]` 汇总：

```text
[漏斗][抓取] 总接收 3180
  ├─ 语言过滤 -2
  ├─ VIP/不可读过滤 -134
  ├─ 重复折叠 -833
  ├─ 轮询重复跳过 -...
  ├─ 去重通过（新 canonical）...
  ├─ 其中数据库已存在 -...
  └─ 实际新入库 ...
[漏斗][LLM] 候选 20 → 重要性过滤 -13 → 缓存 0 → 发送 7
            → 匹配 7（有公司 3 / 空 4）→ 未匹配 0
[漏斗][Excel] 输入 20 → 板块 -2 → 无利好 -15 → 未上市 -6
              → 非主板 -4 → 金融 -0 → 大市值 -0 → 星级 -1
              → 重复 -0 → 输出 2
[漏斗][产物] incomplete: 2212 条 → output/incomplete
```

这样每一步“过滤了什么、留下了什么、分析了什么”都能直接对应。

#### 源码位置

| 统计块 | 源码 |
|---|---|
| 抓取计数器初始化 | [scheduler.py:79](<%FIN_WORKSPACE%/交易/scheduler.py#L79>) |
| 单条消息过滤/去重/入库 | [scheduler.py:184](<%FIN_WORKSPACE%/交易/scheduler.py#L184>) |
| 抓取漏斗汇总 | [scheduler.py:584](<%FIN_WORKSPACE%/交易/scheduler.py#L584>) |
| LLM 分析统计 | [benefit_analyzer.py:187](<%FIN_WORKSPACE%/交易/utils/benefit_analyzer.py#L187>) |
| LLM 漏斗输出 | [benefit_analyzer.py:295](<%FIN_WORKSPACE%/交易/utils/benefit_analyzer.py#L295>) |
| Excel 过滤统计入口 | [excel_exporter.py:211](<%FIN_WORKSPACE%/交易/utils/excel_exporter.py#L211>) |
| Excel 漏斗输出 | [excel_exporter.py:544](<%FIN_WORKSPACE%/交易/utils/excel_exporter.py#L544>) |
| 多分类转换统计 | [scheduler.py:771](<%FIN_WORKSPACE%/交易/scheduler.py#L771>) |

#### 调用链

```text
start_batch()
  → spider.fetch_range()
  → handle_message(item)
       ├─ 中文/VIP 过滤
       ├─ Rubric 重要性
       ├─ dedup.check()
       ├─ SQLite save()
       └─ JSONL save()
  → _analyze_benefits()
       → _analyze_benefits_llm()
       → BenefitAnalyzer.analyze_items()
  → _export_excel()
       → export_to_excel(stats_out=...)
  → _convert_jsonl_to_excel()
       → convert_jsonl_files() × export_targets
  → 输出 [漏斗] 汇总
```

#### 抓取阶段字段

| 字段 | 含义 |
|---|---|
| `total_received` | 每个 spider 返回的条目都先加 1，包含重复和跨运行旧稿 |
| `total_filtered_unreadable` | VIP/付费/登录墙/空内容 |
| `total_filtered_lang` | 非中文 |
| `total_filtered_importance` | 低于当前入口重要性门槛 |
| `total_duplicates` | 被 `dedup.check()` 判重并尝试折叠的条数 |
| `total_multi_source` | 折叠后达到多平台验证的 canonical 数 |
| `total_repeat` | 同一 `source+id` 已处理过，直接跳过 |
| `total_new` | 通过去重检查的新 canonical；**包含跨运行已存在** |
| `total_existing` | 通过去重但 DB 已有同一 `source+id` |
| `total_stored` | 真正写入 DB/JSONL 的条数 |

关系：

```text
total_new = total_stored + total_existing
total_received
  ≈ 语言/VIP/重要性过滤
  + total_duplicates
  + total_repeat
  + total_new
```

`total_new` 不是“实际新入库”，两者不能混用。

#### LLM 阶段字段

| 字段 | 含义 |
|---|---|
| `candidates` | 传入 `analyze_items()` 的候选数 |
| `skipped_importance` | 低于 `llm.min_importance`，未送 LLM |
| `cache_hits` | 历史结果按 id 命中，或内容 hash 命中内存缓存 |
| `eligible` | 过滤/缓存后、截断前的可分析数 |
| `sent` | 实际组成 batch 发送的条数 |
| `matched` | LLM 返回中能按 id 匹配上的条数 |
| `with_benefit` | 返回了非空 `benefit_companies` 的条数 |
| `empty_benefit` | 分析了但返回空数组的条数 |
| `missing` | 补分析后仍没有返回结果的条数 |
| `retries` | 缺失 id 补分析/拆半重试次数 |

关系：

```text
eligible = candidates - skipped_importance - cache_hits
sent = eligible                       # max_analyze=0
sent = min(eligible, max_analyze)     # max_analyze>0
matched + missing = sent
with_benefit + empty_benefit = matched
```

注意：`raw` 报表包含 `input` 的全部条目，不是只包含 `sent`；未分析、缓存命中、LLM 返回空数组的条目都会保留，只是利好列为空。`with_benefit` 只统计本次实际发送并返回非空公司的条数，缓存命中单独计在 `cache_hits`。

#### Excel 阶段字段

| 字段 | 含义 | 计数单位 |
|---|---|---|
| `input` | 传入导出的资讯数 | 资讯 |
| `raw` | 未处理报表条数 | 资讯 |
| `removed_stock` | 板块过滤删除的资讯 | 资讯 |
| `removed_no_benefit` | 没有任何利好公司的资讯 | 资讯 |
| `removed_unlisted` | 未上市股票 | **股票** |
| `removed_non_main` | 非主板股票 | **股票** |
| `removed_finance` | 全是金融类利好的资讯 | 资讯 |
| `removed_large_cap` | 全是大市值利好的资讯 | 资讯 |
| `removed_low_star` | 不足最低星级的资讯 | 资讯 |
| `removed_duplicate_benefit` | 利好公司组合重复的资讯 | 资讯 |
| `final` | 最终写入 processed 的资讯 | 资讯 |

关键口径：

- `removed_unlisted` / `removed_non_main` 是**股票数量**，不是资讯数量，所以不能直接拿来做资讯条数减法；
- `removed_no_benefit` 包含“没送 LLM 的低重要性条目”和“LLM 返回空数组的条目”；
- 各 `removed_*` 是顺序过滤的阶段计数，可能有重叠，不能简单相加等于 `input`；
- `raw` 在过滤前写入，保留全部 `input`；
- `final` 只在 processed 真正生成时才有值，过滤为空时记 0。

#### 产物字段

`_convert_jsonl_to_excel()` 对每个 `export_targets` 记录：

```text
files      命中的 JSONL 文件数
records    写进该分类的行数
output_dir 该分类目录
```

所以 complete / incomplete / significant 的条数来自同一份全量 JSONL，只是分类门槛不同。

#### 回填模式的差异

`run_complete.py --reanalyze-hours` 走 `_reanalyze()`，**不调用 `start_batch()`**，因此：

- 不打印 `[漏斗][抓取]`；
- 仍会打印 `[漏斗][LLM]` 和 `[漏斗][Excel]`；
- 不产生 `[漏斗][产物]`，因为回填只做 LLM 报表，不做三分类转换。

### 实时模式（`run_mode: realtime`）

没有固定时间窗口：持续轮询 / WebSocket 只处理新出现的条目，经跨源去重后入库；"范围"就是自启动以来的增量。

### 其它时间相关参数

- 多平台折叠的匹配窗口：`dedup.fold.window_hours`（默认 48 小时），只用于判断是否为同一报道，**与抓取范围无关**。
- 同一份稿在轮询中只计一次（按 `source + id`），不会重复折叠或重复计数。

## 多平台折叠与"多平台验证[M]"

同一篇报道常被多家平台转发或改写，系统按以下方式处理：

1. 首次收录的那条作为主记录（canonical）；
2. 后续重复报道不再单独入库，而是**折叠**到主记录上：
   - `folded_sources`：被折叠报道的来源、链接、标题、发布时间
   - `folded_count`：累计折叠条数（含同平台重复）
   - `is_multi_source`：覆盖 ≥2 个平台时为 `true`
3. 报表 / 查询中，主记录来源显示为 `东方财富[M]`，`多平台验证` 列列出"东方财富、同花顺、财联社"。

判定规则（`utils/dedup.py`）：

- 内容哈希相同，或归一化标题完全相同（会去掉"财联社11月23日电，"这类前缀）
- 标题字符二元组相似度 ≥ 0.85
- 标题相似度 ≥ 0.60 且正文前 200 字相似度 ≥ 0.80
- 正文前 200 字相似度 ≥ 0.95（同稿转载）
- 以上都要求两边数字集合互相包含，避免把"11月22日汇总 / 11月23日汇总"、"PMI 48.7 / 51.2"这类模板化标题误合并

同一份稿在轮询中反复出现时只计一次，不会重复折叠。相关开关与阈值见 `config.yaml` 的 `dedup.fold`。

如果历史 JSONL 里已经有重复（多次运行重复追加），可运行归档去重工具：

```bash
python -m utils.dedupe_jsonl            # 预览
python -m utils.dedupe_jsonl --apply    # 执行（按 source+id 只保留一条，优先保留折叠信息）
```

## 各数据源说明

| 数据源 | 反爬难度 | 实时性 | 推荐模式 | 核心价值 |
|--------|---------|--------|---------|---------|
| 金十数据 | 中 | ⭐⭐⭐⭐⭐ | WebSocket | 7x24快讯、财经日历、宏观数据 |
| 财联社 | 中高 | ⭐⭐⭐⭐ | 轮询(5s) | A股电报，最及时的A股快讯 |
| 东方财富 | 低-中 | ⭐⭐⭐⭐ | 轮询(5s) | 7x24快讯、个股新闻、数据全面 |
| 格隆汇 | 中高 | ⭐⭐⭐ | 轮询(10s) | 港股/中概股视角 |
| 同花顺 | 中 | ⭐⭐⭐⭐ | 轮询(8s) | 快讯质量高、A股覆盖全 |
| 证券时报 | 低-中 | ⭐⭐⭐ | 轮询(10s) | 官方权威媒体 |

## 统一消息模型 (NewsItem)

```python
{
    "id": "jin10_20240115001",        # 源站原始ID
    "source": "jin10",                # 来源标识
    "source_name": "金十数据",          # 来源中文名
    "title": "快讯标题",               # 标题
    "content": "详细内容...",          # 正文
    "url": "https://...",             # 原文链接
    "publish_time": 1705288200.0,     # 发布时间戳
    "category": "快讯",                # 分类
    "channel": "telegraph",           # 频道
    "importance": 3,                  # 重要性(1-5)
    "importance_reason": "rubric_v1 单个公司公告：命中公司名前缀",  # 判定依据
    "related_stocks": ["000001"],     # 关联股票
    "tags": ["政策", "金融"],          # 标签
    "is_breaking": true,              # 是否突发
    "is_update": false,               # 是否更新稿
    "content_hash": "...",            # 内容哈希(去重用)
    "folded_sources": [...],          # 被折叠的重复报道(来源/链接/标题/时间)
    "folded_count": 3,                # 折叠条数
    "is_multi_source": true,          # 是否多平台验证([M])
}
```

## 重要性等级

| 等级 | 判定标准 | 典型内容 |
|---|---|---|
| **5 全局级** | 改变全国/跨市场资产的贴现率、税负、制度、风险偏好；或全球系统性事件 | 政策利率/降准降息、重大财政税制、全国性资本市场制度、跨行业监管 |
| **4 行业/资产类级** | 只改变一个行业或一类资产的供需、价格、规则、成本 | 国家部委单一行业政策、地方行业政策、行业协会规则、行业级价格变化 |
| **3 单一发行人级** | 只改变一家公司的现金流、估值、治理或经营 | 业绩、合同、回购、分红、产品、项目、单公司处罚/立案 |
| **2 观察级** | 有新增、可验证的事实，但指不出直接定价路径 | 例行宏观数据、项目进展、行业统计/综述、局部事故 |
| **1 无可交易新增信息** | 没有新增、可验证的事实 | 纯行情、汇总复述、预测/假设、评论/表态、传闻 |

优先级：**5 > 4 > 3 > 2 > 1**，先过事实闸门，再按影响范围取最高。完整规则见 [docs/importance-rubric.md](docs/importance-rubric.md)（v2.0，2026-12-15 批准）；历史版本见 [docs/importance-rubric-v1.1.md](docs/importance-rubric-v1.1.md)。

## 后续模块规划

本系统是完整交易信号捕捉系统的第一阶段（讯息收集）。后续阶段包括：

1. **信号分析引擎**：基于 NLP / LLM 对新闻进行情绪分析、事件提取、影响评分
2. **股票关联引擎**：自动识别新闻关联的个股、行业、概念板块
3. **信号评分系统**：多维度打分（重要性×情绪×热度×时效性）
4. **实时推送模块**：WebHook / 钉钉 / 企业微信 / 邮件告警
5. **回测框架**：历史新闻数据 + 行情数据回测信号有效性

## 定时清理

安装每天 03:30 的清理任务：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install_cleanup_task.ps1
```

手动清理：

```powershell
python -m utils.cleanup_artifacts --days 7 --apply
```

## 注意事项

1. **接口变化**：财经网站接口可能随时调整，如某源抓取失败，请用浏览器开发者工具重新抓包
2. **反爬策略**：请合理控制抓取频率，避免对目标站点造成压力
3. **数据用途**：本系统仅供学习研究使用，请遵守相关法律法规和网站服务条款
4. **投资建议**：系统输出的信号仅供参考，不构成任何投资建议

## 常见问题

**Q: 某个数据源抓不到数据怎么办？**

A: 先运行 `python test_sources.py <源ID>` 看具体错误。常见原因：
- 接口 URL 或参数变更，需要重新抓包
- 被反爬拦截，可尝试增加请求间隔、添加 Cookie、使用代理
- 网络问题（需代理/VPN）

**Q: 如何添加新的数据源？**

A: 在 `spiders/` 目录下新建文件，继承 `BaseSpider`，实现 `fetch()` 方法，然后在 `spiders/__init__.py` 的 `SPIDER_MAP` 中注册。

**Q: 数据保存在哪里？**

A: 
- SQLite 数据库：`data/news.db`
- JSON 归档：`output/news/news_YYYYMMDD.jsonl`
- 日志：`logs/spider.log`

## 许可证

本项目采用 **MIT License**，详见 [LICENSE](LICENSE)。
