# output 目录说明

`output/` 不入库（见 `.gitignore`），本页说明它的布局与清理方式。

按用途分三类：**在用数据** / **业务报表** / **历史归档**。

## 在用数据

| 目录 | 内容 | 生成方 |
|---|---|---|
| `news/` | `news_YYYYMMDD.jsonl`，按天的原始资讯（含折叠字段） | `jsonl_io.py` 原子写 |
| `qwen4max/` | `llm_payload_*.jsonl` / `llm_results_*.jsonl`，LLM 输入输出审计 | `benefit_analyzer.py` |
| `information_weight/` | `weights_YYYYMMDD.jsonl`，W 评分审计（当前 W 即 importance 主判定；旧文档曾称 shadow） | `information_weight_shadow.py` |

`*.lock` 是跨进程写锁，运行时自动创建。锁文件用完不删，每个写过的日期都会留一个残留，
由清理任务统一处理。

## 业务报表

| 目录 | 内容 |
|---|---|
| `complete/raw/` | `news_YYYYMMDD_raw.xlsx`，LLM 处理前的全量候选 |
| `complete/processed/` | `news_YYYYMMDD_processed.xlsx`，过滤后的利好清单 |
| `incomplete/` | 全量分类报表（含重要性列） |
| `significant/` | 重要性 ≥3 的分类报表 |
| `reports/` | rubric 抽样、回归对比等分析产物 |

文件名后缀含义：

- `_partial_HHMMSS` —— 导出时行数变少，疑似数据不完整，保留旧版并另存；
- `_locked_HHMMSS` —— 目标 Excel 被占用，另存的副本。

两者都可用 `python -m utils.cleanup_artifacts --days 7 --apply` 清理。

## 历史归档

`archive/` 下按批次命名（`<来源>_<YYYYMMDD>`），只读，可整体删除：

| 目录 | 内容 |
|---|---|
| `news_jsonl_bak_20261207.zip` | 2026-12-06/07 去重与 canonical 迁移前的 jsonl 备份（30.3MB→4.7MB 压缩） |
| `flash_test_20261212/` | flash 模型的对照测试产物 |

> 2026-12-15 整理：output 下 14 个 `_partial_`/`_locked_`（约1.2MB）已清理；
> 空目录 `superseded_partial_20261212/` 已移除；旧日志已压缩到 `logs/archive/`。

**新批次一律落在 `archive/<标签>_<时间戳>/`，不要放在 `news/backup/` 这类业务目录下。**
一次性迁移脚本可以直接 `--archive-to <标签>` 让工具按这个约定归档。

## 定期清理

```powershell
# 预览：_locked_ / _partial_ / .stale / .tmp + 陈旧的 .lock
python -m utils.cleanup_artifacts --days 7
# 执行
python -m utils.cleanup_artifacts --days 7 --apply
# 不删，改为归档到 archive/<标签>_<时间戳>/
python -m utils.cleanup_artifacts --days 7 --apply --archive-to superseded
# 保留 .lock 不处理
python -m utils.cleanup_artifacts --days 7 --apply --no-locks
```

计划任务 `EconomyFinance-Cleanup` 每天 03:30 跑一次（`scripts/run_cleanup.ps1`）。

`.lock` 的清理是有条件的：文件必须**没被任何进程持有**（能独占打开），且最后一次修改
已超过 60 秒，否则跳过，避免删掉正在使用的锁。`archive/` 本身不会被自动清理，需要时手动删。
