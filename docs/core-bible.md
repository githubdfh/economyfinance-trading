# 核心圣经（CORE BIBLE）

> 最后校准：2026-12-14 · v0.12.10 · commit `9ad72d2`
> 读法：先看 §1 铁律；改代码前看 §3、§4；发布看 §7。
> 本文件只记**结论**，推导与实测过程在 `CHANGELOG.md` 里按版本可查。

---

## 1. 铁律（违反会出事）

1. **先测再改**。`python -m unittest discover` 66 项，全绿才能提交。
   改代码前先 read 文件，不要凭记忆写。
2. **发布 = 五件事**：CHANGELOG（顶部版本行 + 总览表 + 详细段）、README 版本行、
   commit、push、tag + GitHub Release。缺一不算发布。
3. **时区一律 CST**。`models/news_item.py` 的 `publish_datetime` 是唯一入口。
4. **去重预热窗口必须盖住批量窗口**：
   `seed_hours = max(dedupe.window/3600, 批量窗口跨度 + 1)`。
   只预热 48h 而窗口是 79.8h → 老稿每轮被当成全新 canonical 重新注册 →
   `folded_count` 每跑 +1、JSONL 每轮都变。**这是最重要的一个坑。**
5. **折叠必须幂等**：命中 `folded_sources` 里已有的重复 → 直接 no-op，不再 `+= folded_count`。
6. **缓存指纹**：`cache_key = sha1(provider|model|system_prompt|content_high|content_normal|content_low)`。
   动 system prompt 或截断参数 → 全部 LLM 缓存失效（要重花钱）。
   只改 `_USER_PROMPT_TEMPLATE`（用户侧排版）不影响指纹。
7. **默认 batch 窗口是「上一交易日收盘 → 今日开盘(09:30)」**，周末是上周五 15:00 → 现在。
   **今天 09:30 之后的数据不在默认窗口里**（会「空跑」）。
   要抓「今日 0 时至今」用 `python run_today_window.py`。
8. **API Key 不能混用**：`token-plan.*` 端点只能用 `QWEN_TOKEN_PLAN_API_KEY`（`sk-sp-` 前缀）；
   `DASHSCOPE_API_KEY`（`sk-`）只适 `dashscope.aliyuncs.com`。混用 = `401 Invalid API-key`。
   解析优先级：`QWEN_TOKEN_PLAN_API_KEY` → `TOKEN_PLAN_API_KEY` → `DASHSCOPE_API_KEY`。
9. **Excel 保护不可绕过**：行数变少 → 另存 `_partial_HHMMSS`；文件被占用 → `_locked_HHMMSS`；
   过滤后为空 → 跳过 processed，绝不用空表覆盖旧表。
10. **只报实测数字**。没量到就说不确定。
11. 数据修复用脚本 + 一次性核对，**不要手改 DB**。

---

## 2. 项目速览

| 项 | 值 |
|---|---|
| 根目录 | `%FIN_WORKSPACE%\交易` |
| Python | `%FIN_WORKSPACE%\.venv\Scripts\python.exe` |
| 仓库 | https://github.com/githubdfh/economyfinance-trading |
| 版本 | **v0.12.10**（2026-12-14） |
| 入口 | `run_complete.py`（抓取+LLM+导出）、`run_incomplete.py`、`run_significant.py` |
| 自定义窗口 | `run_today_window.py`（今日 00:00 → now） |
| 测试 | `python -m unittest discover`（66 项） |

```
scheduler.py        SignalCollector：抓取、去重折叠、分析、导出的主流程
spiders/            6 个源：jin10 / cls / eastmoney / gelonghui / ths / stcn
> base.py           fetch_range 分页循环，page_parallel 并发预取
storage/            sqlite_storage.py（主库）、json_storage.py（按天 JSONL）
utils/
  benefit_analyzer.py   LLM 利好分析（分批、并发、缓存、去重）
  llm_client.py         OpenAI 兼容客户端 + Key 解析
  dedup.py              三层去重：内容哈希 / 归一化标题 / bigram Jaccard（带倒排索引）
  rubric_v1.py          重要性定级 rubric（v1.0）
  importance.py         旧的重要性打分 + 颜色/标签
  excel_exporter.py     complete 报表
  jsonl_to_excel.py     JSONL→incomplete/significant 报表
  cleanup_artifacts.py  .lock / _partial_ / .stale / .tmp 清理 + --archive-to
output/              news/*.jsonl、complete/raw|processed、incomplete、significant、archive…
data/news.db         SQLite 主库（news 表）
prompts/             finance_news_analyst.md（system prompt，改这个会让缓存失效）
```

---

## 3. 数据流

```
6 个 spider.fetch_range(window_start, window_end)
  → 按源顺序 handle_message(item)：
      不可读过滤 → clean_text → rubric_v1 定级 → 语言过滤 → 重要性门槛
      → dedup.check(item)（seed 自 DB 最近窗口）
          新 canonical → SQLite save + JSONL save
          duplicate    → _fold_duplicate → folded_sources / is_multi
  → collected_items → benefit_analyzer（分批 30 / 并发 8 / 缓存 llm_results）
  → excel_exporter（complete）+ jsonl_to_excel（incomplete / significant）
```

- **按源顺序处理**：不是结果顺序；并发只发生在 fetch 阶段。
- **折叠落盘延迟**：批量模式 `_defer_folds=True`，处理完所有源 `_flush_folds()` 一次批量写。
- **缓存**：`_id_cache` 按 item.id 命中 `llm_results_*.jsonl`，跨运行幂等。
- **导出签名跳过**：`output/.export_state.json` 存 signature（窗口日期+目标参数+jsonl size/mtime），
  一致就跳过整轮转换（`[JSONL转换] 输入未变化…跳过本轮导出`）。

---

## 4. 性能账本（同一窗口、无 LLM 调用的完整跑）

| 版本 | 耗时 | 做了什么 |
|---|---|---|
| 基线 | 86.3s | 抓取 76s（6 源串行）+ LLM 9s + 导出 1s |
| v0.12.5 | 14.2s | SQLite 连接复用 / JSONL 增量读 / 源级并行 / 折叠批量落盘 |
| v0.12.6 | 7.0s | 格隆汇分段并行 / 4 源页级并行 / 删 67 行死代码 |
| v0.12.7 | ~5.0s | 插值定位 liveId / 金十分段 / page_parallel 调优 / 解析缓存 |
| v0.12.8 | 4.4s | 并发调参 + SQLite 已存在键内存判重 |
| v0.12.9 | 3.2s | 去重预热窗口 + 折叠幂等 → 导出签名跳过生效 |
| 含 LLM 的一天 | 228s | 抓取 6s + **LLM 221s** + 导出 2s（1564 条，106 次调用） |

### 今日剩余结构（3.2s 空跑）

```text
init 0.08s / handle_message 0.60s / flush_folds 0.18s / 导出(跳过) 0 / fetch ~2s / 启动 ~0.3s
```

### 并发参数（当前 config.yaml）

| 参数 | 值 | 说明 |
|---|---|---|
| `llm.batch_size` | 30 | 摊薄每次 1310 tokens 的 system prompt |
| `llm.concurrency` | 8 | 实测 8/16 并发均 0 错误（16 并发 3.2s 小请求） |
| `jin10.SLICES` | 16 | 金十 max_time 是时间 → 按时间切 16 段并发走游标（1712 条一致） |
| `gelonghui.PARALLEL_SEGMENTS` | 16 | 先插值定位 liveId 起点，再切 16 段并发 |
| `eastmoney.page_parallel` | 8 | 试过 12 → 2.72s 反而慢（限流） |
| `ths/stcn page_parallel` | 12 | |
| 游标型 `cls` | 1（串行） | 有 `_history_cursor` 状态，不能并发 |

### LLM 传输层

- provider 有**隐式前缀缓存**：同 system prompt 第二次 `cached_tokens 1280/1311`（97.6%），
  1.78s → 1.26–1.45s。提示词结构已是「system → 模板 → 变化的资讯列表」。
- 221s 是**解码受限**：97,916 output tokens / 221s ≈ 443 tok/s（并发 4 → 每流 ~111 tok/s），
  所以 batch 翻倍只省输入 token，不会省一半时间。
- 用户侧载荷已压成一行一条 `[n] id|来源|重要性|标题|内容`（−15% 字符，实测
  279.1 → 237.7 input tokens/条，解析 16/16）。**system prompt 未动，缓存指纹未变。**

---

## 5. 配置速查（config.yaml，本地不入库）

```yaml
llm:
  provider: openai
  base_url: https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1
  model: qwen4-max
  max_tokens: 16000
  batch_size: 30
  concurrency: 8
  pricing: {input_price_per_m: 10, output_price_per_m: 30}
  results_dir: ./output/qwen4max
  benefit_dedup: {enabled: true, min_repeat: 2, max_keep: 1}
  allow_legacy_cache: false
batch: {close_time: "15:00", open_time: "09:30", max_pages: 120}
```

环境：`QWEN_TOKEN_PLAN_API_KEY`（User 级变量，115 位，`sk-sp-`）。
从 PowerShell 子进程跑要先
`$env:QWEN_TOKEN_PLAN_API_KEY = [Environment]::GetEnvironmentVariable('QWEN_TOKEN_PLAN_API_KEY','User')`
（本目录的 pwsh 工具环境不继承用户变量）。

常用：

```powershell
python run_complete.py                        # 默认窗口
python run_complete.py --reanalyze-hours 24   # 从 DB 回填 N 小时（不抓取）
python run_complete.py --reanalyze-hours 24 --limit 50
python run_today_window.py                    # 今日 00:00 → now
python -m utils.cleanup_artifacts --dir output --days 7 --apply
python -m utils.cleanup_artifacts --dir output --days 7 --apply --archive-to superseded
```

---

## 6. 坑位清单（都踩过）

| 症状 | 真因 | 处置 |
|---|---|---|
| 每轮「多平台验证」700 条日志、folded_count 涨 | 预热只有 48h，窗口 79.8h | §1 第 4 条；`folded_count` 用 unique(folded_sources) 重算 |
| JSONL 每轮 mtime 变、导出签名永不命中 | 同上 + 折叠重复计数 | 折叠幂等（§1 第 5 条） |
| `401 Invalid API-key` | 用了 `DASHSCOPE_API_KEY` 打 token-plan 端点 | 先 `resolve_api_key_with_source` 看来源 |
| PyCharm 里新 env 读不到 | 进程没重启 | 重启 IDE |
| `.lock` 越积越多 | `jsonl_io.file_lock` 用完不删 | `cleanup_artifacts`（独占探测成功 + mtime>60s 才删） |
| `news/backup/` 混在业务目录 | 2026-12-06/07 手工迁移 | 新批次统一 `output/archive/<标签>_<日期>/` |
| Excel 被占用 / 行数变少 | — | `_locked_` / `_partial_` 后缀，不覆盖旧表 |
| 空跑没数据 | 默认窗口截到今天 09:30 | `run_today_window.py` |
| push 报 Connection reset | GitHub 偶发不通 | 重试；再不行 Git Data API（blob→tree→commit→ref） |

---

## 7. 发布流程

```powershell
# 1) 测试
python -m unittest discover -q          # 66 tests OK
# 2) 文档：CHANGELOG 顶部版本行 + 总览表 + 详细段；README 版本行
# 3) 提交并 push（失败重试，GitHub 会抽风）
git add -A
git commit -m "perf: ..."
git push origin master
# 4) tag + Release（api.github.com 可用；token 取自 git credential fill）
git tag -a vX.Y.Z -m "..."
git push origin vX.Y.Z
# 然后 POST /repos/githubdfh/economyfinance-trading/releases  {tag_name, name, body}
```

> 坑：**Release API 若在 tag push 之前调用，会自动把 tag 建在默认分支 HEAD（旧 commit）**。
> 顺序必须是先 push tag，再建 Release；如果顺序错了，用 PATCH `/git/refs/tags/<tag>` 修。

---

## 8. 版本里程碑

| 版本 | 要点 |
|---|---|
| v0.12.3 | 401 定位与 Key 来源日志 |
| v0.12.4 | `.lock` 清理 + `--archive-to` 归档 |
| v0.12.5 | 连接复用 / 增量读 / 源级并行 / 折叠批写：86.3→14.2s |
| v0.12.6 | 格隆汇分段 / 页级并行：→7.0s |
| v0.12.7 | 插值 / 金十分段 / 解析缓存：→~5.0s |
| v0.12.8 | 并发调参 + SQLite 内存判重：→4.4s |
| v0.12.9 | 去重预热窗口 + 折叠幂等：→3.2s（导出跳过生效） |
| v0.12.10 | 紧凑提示词（−15% 载荷，system prompt 不动） |

---

## 9. 还没做 / 下一步方向

- **输出侧再压**：98k output tokens（~62/条）要动 schema（去 `name`、数组式紧凑）→ 会碰解析与质量。
- **去重引擎确定性**：上次试「折叠幂等」时发现 seed 窗口不一致是根因；已修，但 seed 仍是 48h 设计，
  今后扩大窗口记得同步改 `_seed_dedup_from_db` 的 hours。
- 日常自动：Windows 计划任务 `EconomyFinance-Cleanup` 每天 03:30。
- `.stale` 文件清理已并入 `cleanup_artifacts`。
