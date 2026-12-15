# 标注 / 复验目录（v1.1 历史）

> **历史归档**：本目录保存 2026-12-06 的 v1.1 人工复验成果；当前标准是
> [Rubric v3.0](../docs/importance-rubric.md)，v2.0 归档 [importance-rubric-v2.0.md](../docs/importance-rubric-v2.0.md)。
> 当前离线评测在 `analysis/rubric_eval/`（v1.5/v2.0 历史）与 `analysis/info_weight/`（当前 W）。

## 文件

- **xlsx**：`复验样本_20261206_定稿版.xlsx`（20/20 一致）、`..._清洗版.xlsx`、
  `复验样本_20261206.xlsx`（原始）、`测试集_20261206.xlsx`（上一版）。
- **packages/**：对应该 4 个版本的 zip 分发包。
- **reports/**：`敲定报告/敲定数据`（定稿）、`复验报告_本周_清洗版`、`复验报告_20261206`、
  `测试集_20261206`，以及对应样本/明细 csv。
- **脚本/说明**：`make_rubric_test.py`、`make_week_sample.py`、`clean_week_sample.py`、
  `finalize_rubric.py`、`final_guide.html`、`week_review_guide.html`、`*_manifest_20261206.json`。

14 个曾被 `.gitignore` 的 xlsx/zip/csv/json 已于 v0.14.1 纳入 git。

## 复验方式（历史）

打开定稿版 Excel，对照标题/正文/链接看“自动等级/规则/理由”，在“人工复核(1-5)”填判断。
自动等级是当时 `utils/rubric_v1.py` 的规则初判，不是人工 gold；完整历史标准见
[importance-rubric-v1.1.md](../docs/importance-rubric-v1.1.md)。

## 重新生成（历史 v1.1）

```powershell
python annotation/make_rubric_test.py
python annotation/make_week_sample.py
python annotation/clean_week_sample.py
python annotation/finalize_rubric.py
```

VIP/不可读过滤实现见 `utils/content_filter.py`，接入 `scheduler.handle_message()`（去重入库前）。
