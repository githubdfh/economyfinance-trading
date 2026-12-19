# 工作区清单与整理记录（2026-12-19，v0.15.0）

本页回答三个问题：**哪些文件应纳入 git、哪些是运行数据、哪些已精简/归档。**

## 1. 版本管理内（git tracked）

| 类别 | 位置 | 说明 |
|---|---|---|
| 当前标准 | `docs/importance-rubric.md` | **v3.0：信息权重 W 唯一主判定**；W0→1…W4→5，RED 单列 |
| 标准归档 | `docs/importance-rubric-v2.0.md`、`-v1.1.md` | 历史标准，不再作为当前判定 |
| W 设计与证据 | `docs/information-weight-system.md` + `analysis/info_weight/` | 规则、人工复核、教师标签、语义学生实验 |
| 重要性历史评测 | `analysis/rubric_eval/` | v1.5 规则/语义、v2.0 同题重标 |
| 早期人工复验 | `annotation/` | 2026-12-06 v1.1 标注入库资料；14 个原被 `*.xlsx`/`*.zip`/`*.csv` 忽略的成果已 `git add -f` |
| 复现脚本 | `analysis/info_weight/*.py`、`analysis/rubric_eval/*.py` | 仅保留当前有效脚本；已删除过时根目录 Excel 修理脚本与中间训练文件 |
| 代码/测试 | `*.py`、`test_*.py` | `python -m unittest discover -q`：**102 tests OK** |
| 运维脚本 | `scripts/install_cleanup_task.ps1`、`scripts/run_cleanup.ps1` | 定时清理 |
| 恢复脚本 | `scripts/repair_pending_importance.py` | W 被 429/中断后的待判定行回填旧规则（DB+JSONL） |
| 回填脚本 | `scripts/backfill_w_rubric.py` | 分批重评 LEGACY→W；按块原子提交 JSONL+SQLite，可重跑续上 |
| 版本/运维文档 | `CHANGELOG.md`、`docs/core-bible.md`、`docs/output-layout.md`、本页 | 版本与维护入口 |

## 2. 运行数据（git ignored，保留）

| 路径 | 内容/大小 | 为何保留 |
|---|---|---|
| `config.yaml` | 本地 LLM key 等配置 | 含密钥，**不得入库**；模板 `config.example.yaml` 已入库 |
| `data/news.db` | 100.8MB 当前主库 | 业务数据 |
| `data/embedding_cache.db` | 13.5MB embedding 缓存 | 可重建但省调用时间 |
| `data/backup/*.db` | 2×约51MB，2026-12-07 canonical 修复前备份 | 历史数据证据，未删 |
| `output/news/` | 81MB JSONL 全量归档 | 业务数据 |
| `output/incomplete` / `significant` / `complete` / `qwen4max` / `reports` | 报表与审计 | 业务产物 |
| `output/archive/` | 5.7MB（已压缩旧 JSONL 备份 30.3→4.7MB + flash test） | 历史归档 |
| `output/backup/` | 3.5MB 旧版/隔离报表 | 历史归档 |
| `logs/` | 1.8MB 当前日志 + `archive/logs_before_20261215.zip` 5.1MB | 当前/压缩旧日志 |

## 3. 本次已精简/归档

- **git rm 5 个过时根脚本**：`fix_excel_by_com*.ps1`、`fix_excel_columns.ps1`、
  `fix_excel_headers.ps1`、`remove_duplicate_columns.py`（2026-10 一次性旧路径脚本，无引用）。
- **git rm 6 个中间训练文件**：`semantic/embeddings60.npz`、`embeddings100.npz`、
  `teacher100_labels.json`、`build_teacher100.py`、`embed_teacher100.py`、`embed60.py`；
  只保留最终 300 条教师/60 条人工数据与训练脚本。
- **新增入库 14 个 annotation 成果**：4 个复验/测试集 xlsx、4 个分发包 zip、
  6 个报告 csv/json；此前被 `.gitignore` 的 `*.xlsx`/`*.zip` 等规则挡住。
- **旧日志压缩**：27 个旧日志/临时日志整理为 `logs/archive/logs_before_20261215.zip`
  （22.1MB→5.1MB）；删除 `logs/rubric_v1_*.py` 临时备份和下载日志。
- **output 临时报表**：删除 14 个 `_partial_`/`_locked_` xlsx（约1.2MB）；删除空
  `archive/superseded_partial_20261212/`。
- **旧 JSONL 备份压缩**：`archive/news_jsonl_bak_20261207/` 12 个文件 30.3MB →
  `news_jsonl_bak_20261207.zip` 4.7MB。
- **Python 缓存**：清理 10 个 `__pycache__`/`.pytest_cache` 目录（可再生成）。
- **文档精简（v0.14.2）**：README/core-bible/信息权重/analysis/annotation 等说明压缩；
  CHANGELOG 保留总览表与近期详情，旧详细段可查 git 历史；W prompt 冻结进
  `prompts/information_weight_v0.2.md`（SHA c846；修复 v0.14.0 文档改动造成的 prompt 漂移），
  不再随设计文档变化。

## 4. 复现入口

```powershell
# 全部测试（102）
python -m unittest discover -q
# W 训练/评估
python analysis/info_weight/semantic/train_semantic_weight.py
# 输出临时文件清理（预览）
python -m utils.cleanup_artifacts --dir output --days 7
```

> 原则：**可追溯的成果进 git；密钥和运行数据库不进去；重复/中间/临时文件精简并写清，
> 业务数据（news.db/output/logs）不因“整理”而丢弃。**
