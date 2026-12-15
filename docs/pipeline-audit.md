# JSONL → Excel 通路审计（2026-12-07，历史）

> 历史审计记录；当前导出链路已多次演进（见 README / CHANGELOG）。核心修复仍有效。

## 审计结果

11-22～12-08 六个日期 JSONL 与 DB 行数一致、非法行/重复 source+id/内容哈希 0；
清理了 5 条重复 key 行与 6 组同内容双 canonical。

## 修复根因（现已内建）

1. **DB 已存在仍写 JSONL** → DB 成功新增后才写 JSONL（跨日期全局 source+id 校验）。
2. **JSONL 只按单日去重** → 全局 source+id 索引，跨日拦截。
3. **跨运行无预热** → 启动加载最近窗口已入库记录到 `DedupEngine`，新重复折叠到既有 canonical。
4. **并发写坏** → 跨进程文件锁 + 唯一临时文件 + 原子替换重试；Excel 被占用另存 `_locked_`。

## 历史数据清理

- 12-05/12-06：删除 eastmoney 双 canonical，保留完整 `folded_sources` 的 cls 记录。
- 11-22：把 DB-only 3 条补回 JSONL，合并 6 组同内容 canonical；重生成对应日报表。
- 备份：`data/backup/news_before_canonical*.db`、`output/backup/quarantine/` 等。
  清理前已核对 DB/JSONL 一致。

## 当前链路（摘要）

```text
JSONL 按 source+id 追加 → duplicate fold → 窗口日期过滤
  → run_complete: complete + incomplete + significant
  → run_incomplete/run_significant: incomplete + significant
  → 列：发布时间 | 来源 | 标题 | 内容 | 重要性 | 信息权重(如有) | [利好(LLM)] | URL
```

注意：2026-12-15 当前标准已为 Rubric v3.0（W 唯一主判定），`重要性` 来自 W 映射。
