# 股票交易信号捕捉系统 - 财经讯息收集模块

财经新闻/快讯采集、重要性评级、利好分析与报表系统。

> 当前版本：**v0.15.1**（2026-12-19）。
> 标准：[重要性 Rubric v3.0](docs/importance-rubric.md)（信息权重 W 唯一主判定）。
> 维护入口：[core-bible](docs/core-bible.md) · [文件清单](docs/workspace-inventory.md) · [CHANGELOG](CHANGELOG.md) · [output 布局](docs/output-layout.md)。

## 功能一页

- **6 大信源**：金十、财联社、东方财富、格隆汇、同花顺、证券时报；HTTP 批量/轮询 + 金十 WebSocket。
- **去重与多平台验证[M]**：内容哈希/标题/topic（TF-IDF + 本地 bge embedding）多层判定；重复报道折叠到最完整的 canonical。
- **重要性 Rubric v3.0**：**W 即重要性**；W0→1星 / W1→2星 / W2→3星 / W3→4星 / W4→5星；RED 为独立红旗（`importance=0`，单列置前）。详见 `docs/information-weight-system.md`。
- **W 评分**：新 canonical 用 qwen4-max + v0.2 规则批量/逐条评分，写 `output/information_weight/weights_YYYYMMDD.jsonl`；缺 key/失败时回旧 v1.5 规则（`importance_band=LEGACY`）。
- **LLM 利好分析**：完整版对达到门槛的资讯找受益 A 股；双报表（raw/processed）+ 批内/跨资讯去重 + 结果缓存。
- **多存储**：SQLite（`data/news.db`）+ 按天 JSONL（`output/news/`）+ CSV/Excel 报表；`NewsItem` 带 `importance*` / `info_weight*` 可审计字段。
- **VIP/不可读过滤、交易日历、窗口化补数、定时清理**。

## 快速开始

```powershell
cd %FIN_WORKSPACE%\交易
copy config.example.yaml config.yaml
# 按需填入 LLM Key，或使用环境变量（详见 config.yaml）
%FIN_WORKSPACE%\.venv\Scripts\python.exe -m unittest discover -q   # 103 tests
```

入口：

| 入口 | 抓取 | 利好分析/LLM 报表 | 输出 |
|---|---|---|---|
| `python run_complete.py` | ✓ | ✓（LLM；失败不回退规则） | raw + processed + incomplete + significant |
| `python run_incomplete.py` | ✓ | ✗ | incomplete + significant（JSONL 全量） |
| `python run_significant.py [--min-importance 3/4/5]` | ✓ | ✗ | 同上；仅 significant 分类受门槛影响 |
| `python run_today_window.py` | ✓ | ✓ | 今日 00:00→现在；适合 09:30 后补抓 |

常用参数：

```powershell
python run_complete.py --reanalyze-hours 96 --limit 0   # 从 DB 回填 LLM 分析，不重抓
python run_complete.py --debug
python query_db.py --hours 6 --importance 3
python query_db.py --stats
python test_sources.py jin10
```

- 关键环境变量：`QWEN_TOKEN_PLAN_API_KEY`（token-plan 端点，`sk-sp-`），也支持 `TOKEN_PLAN_API_KEY` /
  `DASHSCOPE_API_KEY` / `LLM_API_KEY` / `OPENAI_API_KEY`。**不要混用 key/端点**。
- 当前默认模型：`qwen4-max`（Token Plan 兼容端点）；`config.example.yaml` 为模板，`config.yaml` 含密钥不入库。

## 数据流

```text
6 源 fetch_range → 全源按 len(content)+len(title) 降序
  → handle_message：不可读过滤 → 清洗 → 语言过滤 → dedup.check → 存 SQLite/JSONL
  → W-rubric：全部新 canonical 评 W → 映射 importance（W0–W4/RED）
  → benefit_analyzer（llm；batch 30 / 并发 8 / 缓存）→ raw & processed Excel
  → jsonl_to_excel（incomplete / significant）→ 漏斗汇总
```

批量窗口 = 上一交易日 15:00 → 今日 09:30（周末延到当前时刻）；长假由交易日历回退。
`batch.max_pages` 默认 120；09:30 后要抓今天数据用 `run_today_window.py`。

## 重要性 Rubric v3.0（当前）

| W 档 | 含义 | `importance` | 旧标签 |
|---|---|---:|---|
| W4 | 重估 | 5 | 超级 |
| W3 | 模型 | 4 | 重大 |
| W2 | 认知 | 3 | 重要 |
| W1 | 留意 | 2 | 一般 |
| W0 | 无信息 | 1 | 普通 |
| RED | 红旗 | 0（特殊，单列置前） | 红旗 |

- 公式：`W=100×(0.30P+0.15M+0.20I+0.25F+0.10D)/4`；E/D 低封顶 W1、无 micro_anchor 封顶 W2；
  red flag 单列；K 为个人变量，不进通用 W（个人参考 `W×K/4`）。
- 批量 run 先全量评 W 再定 importance，再做利好分析与导出；实时模式入库前逐条评 W。
- 排序：RED 置前 → `importance` → `info_weight` → 发布时间；`importance_floor`/significant 对 RED 豁免。
- 旧 `type5-v1.5` 只在 W 不可用时 fallback（`importance_band=LEGACY`）；旧语义校准不再加载。
- 60 条人工复核：v0.2 完全一致 37/60、±1档 57/60；300 教师语义学生人工仅 20/59（未采用）。
  W4 真实样本 0 条（机制可达，合成压力验证；3 个候选未采用，见
  [W4 核查报告](analysis/info_weight/w4_candidate_report.md)）；尚无行情验证，**不是直接买卖信号**。

完整标准：[docs/importance-rubric.md](docs/importance-rubric.md)；
规则/实验沉淀：[docs/information-weight-system.md](docs/information-weight-system.md)；
历史标准：[v2.0](docs/importance-rubric-v2.0.md) / [v1.1](docs/importance-rubric-v1.1.md)。

## 项目结构

```text
scheduler.py            核心调度（抓取/去重/W-rubric/分析/导出）
run_*.py                入口；query_db.py 查询；scripts/ 定时清理
models/news_item.py     NewsItem（含 importance_band/W 字段）
spiders/                6 信源；storage/ = SQLite + 按天 JSONL
utils/                  dedup / embeddings / benefit_analyzer / excel_exporter /
                        importance_rubric.py（W→星/RED）/ information_weight*.py /
                        rubric_v1.py（旧 fallback）
docs/                   Rubric/信息权重/blog/布局/架构说明
analysis/               rubric_eval（历史 v1.5/v2.0）+ info_weight（W 复核/训练）
annotation/             v1.1 历史人工复验成果（14 个文件已入库）
prompts/                finance_news_analyst.md + 冻结的 information_weight_v0.2.md
data/ logs/ output/     运行数据（不提交；布局见 docs/output-layout.md）
```

## 配置与运维要点

- 重要配置：`database.path`、`sources.<id>.enabled`、`batch.*`、`dedup.fold.*`、
  `filter.*`、`benefit_analysis.*`、`llm.*`、`information_weight.*`。
- 输出：`output/news/` JSONL 全量；`output/incomplete/`、`significant/`、`complete/raw|processed/`
  Excel；`output/information_weight/` W 审计；`output/qwen4max/` LLM 输入输出审计。
- 重要性阈值：`run_significant.py --min-importance` 只看 significant 分类；`importance_floor` 是入库后
  本轮分析/报表门槛（RED 豁免）。
- 清理：`python -m utils.cleanup_artifacts --dir output --days 7 --apply`；
  定时任务见 `scripts/install_cleanup_task.ps1`（每天 03:30）。
- W 评分保护：遇到 429/配额耗尽/请求超时（默认 90s）会立即中止剩余批次
  （`max_retries:0`、`max_failures:3`）；每成功一批就地落盘并每 10 批打进度，
  未评分条目回退 `LEGACY`；被中断的“待信息权重”行可用
  `python scripts/repair_pending_importance.py --apply` 回填旧规则。
- 分批 W 回填：`python scripts/backfill_w_rubric.py --dry-run` 预览；
  `--limit 100` 试跑，默认按旧重要性从高到低、每 100 条一提交（JSONL 先写、SQLite 后提交），
  可反复重跑续上；2026-12-19 已把 5680 条 LEGACY 全部回填为 W。
- Excel 保护：被占用另存 `_locked_`，行数变少另存 `_partial_`，过滤为空不覆盖旧表。
- `config.yaml` 不入库；改默认值请同步 `config.example.yaml`、代码默认值与文档。

## 测试与维护

```powershell
python -m unittest discover -q          # 103 tests OK
python -m unittest test_scheduler_integration -v
```

- 维护先读 [docs/core-bible.md](docs/core-bible.md)（铁律、坑位、发布流程）。
- 文件归属/清理见 [docs/workspace-inventory.md](docs/workspace-inventory.md)。
- 版本记录见 [CHANGELOG.md](CHANGELOG.md)；发布 = CHANGELOG + README 版本行 + commit + push + tag + GitHub Release。

## 说明

接口可能变化，抓取失败请先 `python test_sources.py <源ID>` 再抓包。本项目仅供学习研究，不构成投资建议。
MIT License，见 [LICENSE](LICENSE)。
