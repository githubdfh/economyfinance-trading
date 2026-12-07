# JSONL → Excel 通路审计（2026-12-07）

## 1. 本次检查范围

- `output/news/news_YYYYMMDD.jsonl`：只追加新资讯、source+id 去重、duplicate fold；
- `data/news.db`：与 JSONL 的按日数量对比；
- `output/read` / `output/incomplete` / `output/significant`：转换后的按天 Excel。

## 2. 审计结果

| 日期 | JSONL 行数 | DB 行数 | 非法行 | 重复 source+id | 重复 content_hash |
|---|---:|---:|---:|---:|---:|
| 12-04 | 1947 | 1947 | 0 | 0 | 0 |
| 12-05 | 956 | 956 | 0 | 0 | 1 |
| 12-06 | 643 | 644 | 0 | 0 | 0 |
| 12-07 | 520 | 520 | 0 | 0 | 0 |

已清理 5 条重复 `source+id` 行，latest 4 天不再有重复 key。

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

## 4. 仍待清理的历史异常

- 12-06：DB 有 `cls_2554128`，JSONL 无对应行；该记录与 eastmoney canonical 内容相同，属于历史双 canonical 残留；
- 12-05：eastmoney 与 cls 两条内容相同，互为 folded_sources，属于历史跨运行双 canonical；
- 11-22：DB 比 JSONL 多 3 条，属于更早历史数据。

这些不影响新抓取，但会让历史 read 行数与 DB 不完全一致；需要时可以单独做一次 canonical 合并。

## 5. 转换链路

```text
JSONL 追加（只新 source+id）
  → duplicate fold（更新 canonical 的 folded_sources/folded_count）
  → 按窗口日期筛选
  → 按入口输出 Excel：
       output/complete/
       output/incomplete/
       output/significant/
```

格式：

```text
发布时间 | 来源 | 标题 | 内容 | 重要性 | URL
```

LLM 报表：

```text
发布时间 | 来源 | 标题 | 内容 | 重要性 | 利好 | URL
```
