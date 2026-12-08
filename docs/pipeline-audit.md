# JSONL → Excel 通路审计（2026-12-07）

## 1. 本次检查范围

- `output/news/news_YYYYMMDD.jsonl`：只追加新资讯、source+id 去重、duplicate fold；
- `data/news.db`：与 JSONL 的按日数量对比；
- `output/complete` / `output/incomplete` / `output/significant`：转换后的按天 Excel。

## 2. 审计结果

| 日期 | JSONL 行数 | DB 行数 | 非法行 | 重复 source+id | 重复 content_hash |
|---|---:|---:|---:|---:|---:|
| 11-22 | 395 | 395 | 0 | 0 | 0 |
| 12-04 | 1947 | 1947 | 0 | 0 | 0 |
| 12-05 | 955 | 955 | 0 | 0 | 0 |
| 12-06 | 643 | 643 | 0 | 0 | 0 |
| 12-07 | 2085 | 2085 | 0 | 0 | 0 |
| 12-08 | 647 | 647 | 0 | 0 | 0 |

已清理 5 条重复 `source+id` 行 + 6 组同内容双 canonical；上述日期不再有重复 key 或重复 content_hash。

## 3. 修复的根因

1. **DB 已存在仍写 JSONL**
   - 原逻辑 DB `save()` 返回 False 后仍继续写 JSONL；
   - 现在 DB 成功新增后才写 JSONL。

2. **JSONL 只按单日文件去重**
   - 同一 source+id 可能在两个日期文件中各出现一次；
   - 现在增加全局 source+id 索引，跨日期也拦截。

3. **跨运行没有预热去重引擎**
   - 同一报道被不同来源分别建立 canonical，形成双 canonical；
   - 现在启动时把最近 48 小时已入库记录预热到 `DedupEngine`，新重复会折叠到既有记录。

4. **并发写**
   - 文件锁 + 唯一临时文件 + 原子替换重试；
   - 目标 Excel 被占用时自动改存 `*_locked_HHMMSS.xlsx`。

## 4. 历史异常清理

- 12-05：删除 eastmoney 双 canonical，保留 `cls_2553829`，其 folded_sources 已覆盖 eastmoney/ths/stcn；
- 12-06：删除 eastmoney 双 canonical，补入 `cls_2554128`，保留完整 folded_sources；
- 11-22：把 DB-only 的 3 条记录补回 JSONL，再合并 6 组 eastmoney/ths 同内容 canonical；
- 已重新生成 11-22、12-05、12-06、12-07 的 complete/incomplete/significant Excel；
- 清理前备份：
  - `data/backup/news_before_canonical_20261207_235321.db`
  - `data/backup/news_before_canonical2_20261207_235358.db`
  - `output/news/backup/news_*.canonical_20261207_235329.bak`
  - `output/news/backup/news_*.canonical2_20261207_235401.bak`
  - `output/backup/quarantine/news_* 1 (*).xlsx`（重复的同步副本）

清理后上述日期 JSONL 与 DB 行数完全一致。

## 5. 转换链路

```text
JSONL 追加（只新 source+id）
  → duplicate fold（更新 canonical 的 folded_sources/folded_count）
  → 按窗口日期筛选
  → 按入口输出 Excel 分类：
       run_complete   → complete + incomplete + significant
       run_incomplete → incomplete + significant
       run_significant→ incomplete + significant
```

格式：

```text
发布时间 | 来源 | 标题 | 内容 | 重要性 | URL
```

LLM 报表：

```text
发布时间 | 来源 | 标题 | 内容 | 重要性 | 利好 | URL
```

LLM 输入不读 Excel，直接使用内存/JSONL 的紧凑字段：

```text
id | 来源 | 重要性 | 标题 | 正文（4/5 星 800 字，3 星 400 字，1/2 星 200 字，长文头+尾）
```

`llm.max_analyze=0` 表示不设硬上限；成本随条数近似线性增长。

实际发送/返回会落盘到：

```text
output/complete/llm_payload_YYYYMMDD.jsonl
output/complete/llm_results_YYYYMMDD.jsonl
```

漏回 id 会补分析一次；整批无结果拆半重试，仍缺失则记录日志。
