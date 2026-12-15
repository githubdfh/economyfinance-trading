# 核心圣经（CORE BIBLE）

> 最后校准：2026-12-15 · **v0.14.1** · 见 git log `v0.14.1`
> 读法：先看 §1 铁律；改代码前看 §3、§4；去重调参看 §5；发布看 §8。
> 本文件只记**结论**，推导与实测过程在 `CHANGELOG.md` 里按版本可查。

---

## 1. 铁律（违反会出事）

1. **先测再改**。`python -m unittest discover` 99 项，全绿才能提交。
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
12. **去重要「保留最完整的一篇」**：批量处理前把全源条目按 `len(content)+len(title)` 降序
    排好再 `handle_message` —— 同一事件里最完整的那篇先登记，才是 canonical。
13. **去重环节不调用 LLM**（用户明确要求）。LLM 只用于 `analysis/` 的**离线标注/评测**。
    线上语义判断靠本地 embedding（fastembed / ONNX）。
14. **改 `dedup` 阈值 / 加规则后必须回测** `analysis/` 的 336 对标注（§5），
    并确认 **Skydive 8 条仍能收成 1 组**（§5 的回归用例）。
15. **embedding 模型/库缺失必须自动降级**（`EmbeddingStore.available=False` → 退回纯词面），
    不能把主流程搞挂。
16. **`config.yaml` 不入库**（本地配置）。改默认值要同时改代码里的 `fold_cfg.get(..., 默认值)`
    和本文件 / CHANGELOG；新机器照 §6 重配。

---

## 2. 项目速览

| 项 | 值 |
|---|---|
| 根目录 | `%FIN_WORKSPACE%\交易` |
| Python | `%FIN_WORKSPACE%\.venv\Scripts\python.exe` |
| 仓库 | https://github.com/githubdfh/economyfinance-trading |
| 版本 | **v0.12.18**（2026-12-15） |
| 入口 | `run_complete.py`（抓取+LLM+导出）、`run_incomplete.py`、`run_significant.py` |
| 自定义窗口 | `run_today_window.py`（今日 00:00 → now） |
| 测试 | `python -m unittest discover`（99 项） |
| 评测集 | `analysis/`（336 对 LLM 标注，见 `analysis/README.md`） |
| 本地 embedding 模型 | fastembed 缓存 + 可选 `%FIN_WORKSPACE%\models\Qwen3-Embedding-0.6B-onnx` |

```
scheduler.py        SignalCollector：抓取、去重折叠、分析、导出的主流程
spiders/            6 个源：jin10 / cls / eastmoney / gelonghui / ths / stcn
> base.py           fetch_range 分页循环，page_parallel 并发预取
storage/            sqlite_storage.py（主库）、json_storage.py（按天 JSONL）
utils/
  dedup.py              去重引擎：哈希 / 标题 / bigram Jaccard / topic(TF-IDF+embedding) 四层
  embeddings.py         EmbeddingStore：fastembed ONNX + sqlite 缓存 + 自动降级
  benefit_analyzer.py   LLM 利好分析（分批、并发、缓存、去重）
  llm_client.py         OpenAI 兼容客户端 + Key 解析
  rubric_v1.py          重要性定级 rubric（v1.0）
  importance.py         旧的重要性打分 + 颜色/标签
  excel_exporter.py     complete 报表
  jsonl_to_excel.py     JSONL→incomplete/significant 报表
  cleanup_artifacts.py  .lock / _partial_ / .stale / .tmp 清理 + --archive-to
output/              news/*.jsonl、complete/raw|processed、incomplete、significant、archive…
data/news.db         SQLite 主库（news 表，约 3.2 万行 @2026-12-15）
data/embedding_cache.db   embedding 向量缓存（key=sha1(model|text)）
analysis/            去重评测集（`*_feats.json`、`*_rerank.json`、`*_qwen_emb.json`）+ README
prompts/             finance_news_analyst.md（system prompt，改这个会让缓存失效）
```

---

## 3. 数据流

```
6 个 spider.fetch_range(window_start, window_end)         # 并发抓，asyncio.gather
  → 全源结果**按 len(content)+len(title) 降序**排好（v0.12.11 起，保「最完整」当 canonical）
  → 逐条 handle_message(item)：
      不可读过滤 → clean_text → rubric_v1 定级 → 语言过滤 → 重要性门槛
      → dedup.check(item)（seed 自 DB 最近窗口）
          新 canonical → SQLite save + JSONL save
          duplicate    → _fold_duplicate → folded_sources / is_multi
  → collected_items → benefit_analyzer（分批 30 / 并发 8 / 缓存 llm_results）
  → excel_exporter（complete）+ jsonl_to_excel（incomplete / significant）
```

- **并发只在 fetch 阶段**；dedupe / 入库是单线程顺序处理（顺序 = 完整度降序）。
- **折叠落盘延迟**：批量模式 `_defer_folds=True`，处理完所有源 `_flush_folds()` 一次批量写。
- **缓存**：`_id_cache` 按 item.id 命中 `llm_results_*.jsonl`，跨运行幂等。
- **导出签名跳过**：`output/.export_state.json` 存 signature（窗口日期+目标参数+jsonl size/mtime），
  一致就跳过整轮转换（`[JSONL转换] 输入未变化…跳过本轮导出`）。

---

## 4. 去重体系（v0.12.17 定版）

`DedupEngine.check(item)` 按顺序：

| 层 | 规则 | 说明 |
|---|---|---|
| 0 | `(source, id)` 已见 → `last_repeat=True` | 轮询重复，调用方直接跳过 |
| 1 | `content_hash` 精确 | 同稿 |
| 2 | 归一化标题精确 | `normalize_text` 去来源/日期前缀 + 标点 |
| 3 | 近似 `_find_similar` | 标题 bigram Jaccard（倒排索引 prefilter，`need=ceil(0.30*|A|)`）；`tj≥0.85` 或 (`tj≥0.60` 且 `cj≥0.80`) 或 (`cj≥0.95` 且 `tj≥0.30`)；`numbers_compatible` + 长度预筛；窗口 48h |
| 4 | 话题 `_find_topic_similar` | 同一事件、措辞完全不同：见下 |

### 4.1 topic 层（`_find_topic_similar`）

```text
候选 = 共享一个「罕见英文词」的记录（该词 token_index bucket ≤ 12，如 skydive）
判定 = 全文（标题+正文）字符 bigram 的 TF-IDF 余弦 cos   （df 随 _register/淘汰维护）
      cos < 0.22                                   → 跳过
词面路径：
      cos ≥ 0.30（默认）                           → 候选可收
      若双方标题共享罕见英文词（title_tokens）→ 阈值降到 0.22
      闸门 A：同源 pair（rec.item.source == item.source）→ 要求 cos ≥ 0.50
      闸门 B：cos < 0.45 → 要求 4-gram 重叠 g4 = |∩|/min ≥ 0.15
语义兜底（词面没过时）：
      embedding（本地模型）余弦 ≥ 0.82             → 收
```

配套实现要点：
- `_Record` 存：`doc_tf`（2-gram 计数）、`doc_norm`（归一化全文）、`tokens`（全文英文词）、
  `title_tokens`（标题英文词，折叠时并入）、`embedding`（懒加载）。
- `_token_index` / `_df` / `_doc_count` 随 `_register` 增、淘汰（`_recycle`）减；`clear()` 清空。
- `last_topic_cos` / `last_topic_esim` 记录最近一次命中（回测用）。
- `_fold_duplicate` 幂等；`folded_sources` 条目带 id/source/source_name/url/publish_time/title；
  `is_multi_source` ≥2 平台 → 报表 `[M]`。

### 4.2 canonical 选择（v0.12.11）

`start_batch` 把 6 源结果汇总后按 `len(content)+len(title)` **降序** `handle_message`。
→ 同一事件最完整的那篇先登记成为 canonical。旧逻辑（源顺序+时间正序）谁先扫到谁当，
常是最短的快讯（Skydive 案：43 字金十快讯）。

### 4.3 评测集与结果（`analysis/`，LLM 离线标注）

- 标注：12-14 184 对 + 12-08 152 对 = **336 对**；qwen4-max 判「是否同一件事」（Y=258 / N=78）。
  提示词：「只涉及同一公司/行业/话题不算同一件事」。
- 特征在 `*_feats.json`（cos/esim/tj/g4/cj/lcs/lenr/same_src/num_ov），rerank 分数在
  `dedupe_pairs_rerank.json`，qwen 余弦在 `dedupe_pairs_qwen_emb.json`。
- **pair 级（336 对）**：

| 规则 | 精度 | 召回 | F1 |
|---|---|---|---|
| 词面（双阈值 + 同源/4gram 闸门） | .933 | .868 | .900 |
| **+ embedding ≥ .82（默认，bge-small-zh）** | **.922** | **.922** | **.922** |
| + embedding ≥ .80 | .921 | .953 | — |
| + Qwen3-Embedding ≥ .82（可选，慢 30x） | .927 | .938 | .933 |
| + Qwen3-Embedding ≥ .78 单独 | .944 | .915 | — |
| cross-encoder reranker（bge-reranker-v2-m3-int8） | ≤ .84 / ≤ .92 组合也无提升 → **不采用** |

- **engine 级**（按「被折叠的条目」口径，bge .82）：P .891 / R .946；只词面：P .891 / R .922。
- **回归用例**：Skydive 8 条 → `['NEW','DUP'×7]` 1 组（用 xlsx 附件 + DB seed 复跑）；
  修完后 DB 只剩 1 行 `gelonghui_2810243`（298 字，folded_sources 11）。
- 已知局限：LLM 标注有噪声；「同一栏目不同期 / 开盘 vs 收盘 / 预告 vs 实际」这类语义边界
  词面+小 embedding 仍会错；要再上只有更大模型（Qwen）或 LLM 蒸馏。

---

## 5. 性能账本（同一窗口、无 LLM 调用的完整跑）

| 版本 | 耗时 | 做了什么 |
|---|---|---|
| 基线 | 86.3s | 抓取 76s（6 源串行）+ LLM 9s + 导出 1s |
| v0.12.5 | 14.2s | SQLite 连接复用 / JSONL 增量读 / 源级并行 / 折叠批量落盘 |
| v0.12.6 | 7.0s | 格隆汇分段并行 / 4 源页级并行 / 删 67 行死代码 |
| v0.12.7 | ~5.0s | 插值定位 liveId / 金十分段 / page_parallel 调优 / 解析缓存 |
| v0.12.8 | 4.4s | 并发调参 + SQLite 已存在键内存判重 |
| v0.12.9 | 3.2s | 去重预热窗口 + 折叠幂等 → 导出签名跳过生效 |
| 含 LLM 的一天 | 228s | 抓取 6s + **LLM 221s** + 导出 2s（1564 条，106 次调用） |
| v0.12.15 后 today-window | 24.6s | 含 embedding（bge）、LLM 2 次 8,986→1,637 tokens |

- **embedding 开销**：bge-small-zh 563 条文本 7.2s（13ms/条）；
  Qwen3-Embedding-0.6B 563 条 228.5s（0.41s/条，30x）。
- 每日仿真（含 embedding）：12-08 8.9s、12-14 9.8s（含 seed 48h）。
- **空跑 3.2s 的结构**：init .08 / handle .60 / flush .18 / 导出(跳过) 0 / fetch ~2 / 启动 .3。

### 并发参数（当前 config.yaml）

| 参数 | 值 | 说明 |
|---|---|---|
| `llm.batch_size` | 30 | 摊薄每次 1310 tokens 的 system prompt |
| `llm.concurrency` | 8 | 实测 8/16 并发均 0 错误 |
| `jin10.SLICES` | 16 | 金十 max_time 是时间 → 按时间切 16 段并发走游标 |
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
- 2026-12-14 换紧凑格式后首测：16 条 / 1 次调用 → 输入 3,803、输出 1,031，16/16 解析成功。

---

## 6. 配置速查（config.yaml，**本地不入库**）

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

dedup:
  fold:
    enabled: true
    fuzzy: true
    window_hours: 48
    title_threshold: 0.85
    content_threshold: 0.80
    max_folded: 12
    # v0.12.11–v0.12.17 话题层
    topic_threshold: 0.30
    topic_title_threshold: 0.22
    topic_same_source_threshold: 0.50
    topic_quad_threshold: 0.15
    topic_quad_cos: 0.45
    embedding:
      enabled: true
      model: "BAAI/bge-small-zh-v1.5"
      threshold: 0.82
      cache_path: "./data/embedding_cache.db"
      # 可选升级（更准 ~30x 慢）：
      # model: "Qwen/Qwen3-Embedding-0.6B-Q"
      # model_path: "%FIN_WORKSPACE%/models/Qwen3-Embedding-0.6B-onnx"
      # threshold: 0.82
```

- 环境：`QWEN_TOKEN_PLAN_API_KEY`（User 级，`sk-sp-`）。跑之前：
  `$env:QWEN_TOKEN_PLAN_API_KEY = [Environment]::GetEnvironmentVariable('QWEN_TOKEN_PLAN_API_KEY','User')`
  （pwsh 工具环境不继承用户变量）。
- 依赖：`fastembed>=0.10.0` 已在 requirements.txt（连带 numpy / onnxruntime / tokenizers / huggingface-hub）。
- **embedding 模型下载**：hf-mirror 被限速（~70KB/s）→ 用 **ModelScope**（12.5MB/s）：
  - bge-small-zh：fastembed 自带缓存（`%LOCALAPPDATA%\Temp\fastembed_cache\models--Qdrant--bge-small-zh-v1.5`）
  - Qwen3：`https://www.modelscope.cn/models/Qdrant/Qwen3-Embedding-0.6B-onnx`，下
    `config.json tokenizer.json tokenizer_config.json merges.txt vocab.json special_tokens_map.json onnx/model_quantized.onnx`
    到 `%FIN_WORKSPACE%\models\Qwen3-Embedding-0.6B-onnx\`
  - 模块默认 `HF_ENDPOINT=https://hf-mirror.com`；缺失时自动降级为纯词面。

常用：

```powershell
python run_complete.py                        # 默认窗口
python run_complete.py --reanalyze-hours 24   # 从 DB 回填 N 小时（不抓取）
python run_today_window.py                    # 今日 00:00 → now
python -m utils.cleanup_artifacts --dir output --days 7 --apply
python -m unittest discover -q                # 99 tests
```

---

## 7. 坑位清单（都踩过）

| 症状 | 真因 | 处置 |
|---|---|---|
| 每轮「多平台验证」700 条日志、folded_count 涨 | 预热只有 48h，窗口 79.8h | §1 第 4 条；`folded_count` 用 unique(folded_sources) 重算 |
| JSONL 每轮 mtime 变、导出签名永不命中 | 同上 + 折叠重复计数 | 折叠幂等（§1 第 5 条） |
| **Skydive 8 条重复没折叠** | 标题被各家改写（tj 最高 0.39 < 0.30 门槛）；旧逻辑 canonical=先到的最短稿 | §4.1 topic 层 + §4.2 完整度排序；当天 8→1 修数据（见 §7.1） |
| topic 层 0.22 误合并（同话题不同事件） | 阈值太低、无闸门 | 双阈值 0.30/0.22 + 同源闸门 + 4-gram 闸门 + embedding 兜底 |
| 阈值提到 0.30 后 Skydive 又裂成 2~3 组 | 短稿 cos 只有 0.27/0.28 | 标题共享英文词时阈值降到 0.22（title_tokens） |
| `401 Invalid API-key` | 用了 `DASHSCOPE_API_KEY` 打 token-plan 端点 | 先 `resolve_api_key_with_source` 看来源 |
| DashScope embedding 401 / token-plan 无 embedding 模型 | 该 Key 无 embedding 权限；token plan 模型列表 25 个无 embedding | 走本地 fastembed（§6） |
| hf-mirror 下载 570MB 卡住/限速 | 出口限流 ~70KB/s | 换 ModelScope 直链（12.5MB/s） |
| embedding 首次加载慢 | 模型加载 ~1.1s（Qwen 1.3s）+ 首次计算 | 缓存 `data/embedding_cache.db` 复用；降级兜底 |
| PyCharm 里新 env 读不到 | 进程没重启 | 重启 IDE |
| `.lock` 越积越多 | `jsonl_io.file_lock` 用完不删 | `cleanup_artifacts`（独占探测成功 + mtime>60s 才删） |
| `news/backup/` 混在业务目录 | 2026-12-06/07 手工迁移 | 新批次统一 `output/archive/<标签>_<日期>/` |
| Excel 被占用 / 行数变少 | — | `_locked_` / `_partial_` 后缀，不覆盖旧表 |
| 空跑没数据 | 默认窗口截到今天 09:30 | `run_today_window.py` |
| push / tag push 报 Connection reset / Failed to connect | GitHub 偶发不通（2026-12-15 晚一次 3+4 次失败） | 重试（换 `-c http.lowSpeedLimit=500 -c http.lowSpeedTime=30`）；master 通了但 tag 推不上 → 走 Release API 建 tag（已验证指向 master HEAD），再核对 sha |

### 7.1 2026-12-15 Skydive 数据修复（已做）

- 8 条 Skydive 行合并到最完整的 `gelonghui_2810243`（298 字）：`folded_sources` 11 条，
  删掉其余 7 行 **DB + JSONL**；`folded_count=11, is_multi=1`。
- 重跑 today-window：skydive 行数仍为 1（被折回，没复现）。
- 当天 incomplete 报表因文件被占另存 `news_20261215_incomplete_locked_121052.xlsx`（1 条 skydive）。
- 教训：**修数据要同步 DB 与 JSONL**；修完必须再跑一轮确认不会复现。

---

## 8. 发布流程

```powershell
# 1) 测试
python -m unittest discover -q          # 99 tests OK
# 2) 文档：CHANGELOG 顶部版本行 + 总览表 + 详细段；README 版本行
# 3) 提交并 push（失败重试，GitHub 会抽风）
git add -A
git commit -m "perf: ..."
git push origin master
# 4) tag + Release（api.github.com 可用；token 取自 git credential fill）
git tag -a vX.Y.Z -m "..."
git push origin vX.Y.Z
# POST /repos/githubdfh/economyfinance-trading/releases {tag_name, name, body}
```

> 坑：Release API 若在 tag 不存在时调用，会**自动在默认分支 HEAD 建 lightweight tag**（= 刚 push 的 master HEAD）。
> 若 `git push origin vX.Y.Z` 一直失败，可以直接建 Release 兜底，然后用
> `GET /git/ref/tags/vX.Y.Z` 核对 `object.sha == git rev-parse HEAD`。

---

## 9. 版本里程碑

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
| v0.12.11 | **topic 层**（罕见英文词 + TF-IDF 余弦 0.22）+ 完整度排序；Skydive 8→1 数据修复 |
| v0.12.12 | 8 天 14,755 条回测（旧 94 折 → topic 1,411 → 数字闸门后 988）；`numbers_compatible` 进 topic |
| v0.12.13 | 双阈值（0.30 默认；标题 token 0.22）；`last_topic_cos` |
| v0.12.14 | LLM 离线标注 336 对；同源闸门（cos≥.50）+ 4-gram 闸门（≥.15）→ 精度 .87→.985 / .71→.887 |
| v0.12.15 | **本地 embedding**（bge-small-zh，fastembed ONNX，sqlite 缓存）+ 0.82 兜底 → R .853→.895 |
| v0.12.16 | cross-encoder reranker（bge-reranker-v2-m3-int8）评测：无提升，不采用 |
| v0.12.17 | Qwen3-Embedding-0.6B 评测（F1 .922→.933，但 30x 慢）；`EmbeddingStore.model_path` 支持本地模型 |
| v0.12.18 | **重要性 Rubric v1.5**：4×300 独立 LLM 评测；最终盲测 55.7%→62.7%→76.0%（未加权）；90 tests |
| v0.12.19 | **信息权重 W v0.2 接入 importance 数据管线**：60条人工37/60；300教师语义学生否决；W落库/入表不改importance；95 tests |
| v0.13.0 | **重要性 Rubric v2.0 定稿+版本基线**：影响范围优先；v1.1归档、confirm2按v2.0重标；代码迁移另起版本 |
| v0.14.0 | **Rubric v3.0：信息权重 W 唯一主判定**：W0→1…W4→5；RED独立置前；全量新canonical先评W再定importance；旧v2.0/v1.5仅fallback；99 tests |
| v0.14.1 | **工作区整理与文件收口**：annotation 14成果入库；日志/旧JSONL压缩；临时报表与过时脚本/中间文件精简；见 `docs/workspace-inventory.md` |

---

## 10. 还没做 / 下一步方向

- **去重精度天花板**：词面 + bge 已到 P≈.92/R≈.92（对 LLM 标注，pair 级）。
  剩下的错都是「同栏目不同期 / 开盘 vs 收盘 / 预告 vs 实际」——语义边界。
  可选：Qwen3-Embedding（+1pt F1、30x 慢）或 LLM 蒸馏（但用户不想在去重环节用 LLM）。
- **输出侧再压**：98k output tokens（~62/条）要动 schema（去 `name`、数组式紧凑）→ 会碰解析与质量。
- 日常自动：Windows 计划任务 `EconomyFinance-Cleanup` 每天 03:30。
- `.stale` 文件清理已并入 `cleanup_artifacts`。
- 评测集只有 2 天 336 对，阈值在上面调过 → 有轻微过拟合风险；想扩大可多标几天
  （`analysis/README.md` 有生成方式）。

---

## 11. 重要性 Rubric v1.5 评测（2026-12-15）

详见 `analysis/rubric_eval/README.md`。结论先写：

- 四套互不相交各 300 条（tune1 / fresh / confirm / confirm2），全部 qwen4-max 按
  `docs/importance-rubric.md` 全文离线标注；第一套两遍 + 争议第三遍裁决。
  抽样按当时 `rubric_v1` 预测等级分层（80/70/70/45/35），指标同时报
  未加权和按 `N_h/n_h` 反加权的全库估计。
- **最终盲测是 confirm2（方案冻结后唯一一次）**：未加权/加权
  v1.4 55.7% / 62.6% → v1.5 **62.7% / 67.9%** → v1.5+语义 **76.0% / 81.6%**。
  阶段确认 confirm（后被用于语义选型）：v1.4 53.3% / 57.5% → v1.5 61.0% / 69.2%。
  tune1 的 93%（加权 92.9%）是样本内，fresh 和 tune1 都参与了调规则，不能当验证。
- `type5-v1.5` 主要改动：国家级主体全称 + 外国限定词过滤；国家政策要求同句
  “发文动作 + 文件词”，不再凭“政策/监管/利率”字样就 5；外国央行只认正式
  决议/点阵图，战事只认新升级/全球定价冲击；公司前缀/股票代码/行业规则/
  地方政策/目标价/纯行情等各自收紧。
- 原 20 条人工复验 18/20：W008（欧洲天然气储备）、W017（欧洲央行银行税草案
  表态）降到 1，与新 LLM 标注边界冲突；没有改定稿标准文本。
- 回归：`python -m unittest discover -q` **90 tests OK**（9 个 Rubric 边界 +
  3 个语义校准/调度集成用例）。
- **语义校准器**：`utils/rubric_semantic.py` +
  `analysis/rubric_eval/train_semantic.py`；bge 512d + Qwen3 1024d 拼接，numpy
  逻辑回归，900 条 LLM 标签训练。留一数据集 CV 纯语义 74.4% / 76.4%（未/加权），
  规则命中档 +0.2 后最终盲测 confirm2 76.0% / 81.6%。本地 `config.yaml` 已开启，
  `config.example.yaml` 默认 false；缺模型/失败自动退回规则。
- **速度**：`importance_floor<=1` 时语义延后到语言过滤 + 去重之后。最近一次抓取
  2100 条中只有 61 条新 canonical 需要（占 3%），按 0.78s/条估约 48s；若每条都算
  约 27 分钟。Qwen3 模型 1.1GB。

---

## 12. 重要性 Rubric v2.0（2026-12-15 已批准；v0.14.0 起归档，被 v3.0 取代）

详见 `docs/rubric-review-20261215.md`；新标准是 `docs/importance-rubric.md`（v2.0），
原 v1.1 在 `docs/importance-rubric-v1.1.md`。
版本基线：**v0.13.0**（定稿内容 commit `8787604`；代码迁移另起实现版本）。
**当前状态：v2.0 已归档为 `docs/importance-rubric-v2.0.md`；2026-12-15 晚 v3.0 以 W 为唯一主判定。**

- 已拍板 D1/D2/D3：**影响范围优先**（新增可验证事实 × 能直接重定价的资产范围）；
  **国家部委单一行业全国性政策 5→4**；主 KPI=加权 F1@≥3，护栏=加权 recall@≥4。
- v2 判定顺序：先事实闸门（没新增事实→1），再影响范围（全局5 / 行业4 / 单公司3 /
  观察2 / 无新增1）；不按发布者身份，不因“外国”默认1，不因“龙头/大金额”升级。
- 同题 confirm2 的 300 条按 v2.0 重标：v1.1→v2 一致 72.7%；5 星 34→12，
  加权分布 5 星 3.2%→1.2%、4 星 2.8%→5.2%。5→4 的 11 条多是部委单一行业政策。
- **现行 type5-v1.5 按 v1.1 实现，尚未迁移**；用 v2 标签重评旧模型明显掉分
  （规则+语义 未加权 62.0% / 加权 71.5%），不能把旧标签当 v2 gold。
- 下一步：其余 900 条按 v2 重标 → 用 v2 标签重训/重评规则与语义校准 → 新盲测过线才切线上；
在切换前线上仍是 `type5-v1.5 + 语义校准`。测试 99 tests OK。

---

## 13. 信息权重 Rubric v3.0（2026-12-15，W 唯一主判定）

**v0.14.0 起：W 就是 `importance` 的唯一主判定**（不再是第二轴/仅次级排序）：
W0→1 / W1→2 / W2→3 / W3→4 / W4→5；RED→`importance=0` 单列置前、过滤豁免；
批量 run 去重后对所有新 canonical 全量评 W（不按旧 importance/上限截断），再
映射 importance、利好分析与报表；实时模式入库前逐条评 W。旧 `type5-v1.5` 仅 W
不可用/失败时 fallback（`importance_band=LEGACY`）；旧语义校准不再加载。
标准 `docs/importance-rubric.md`（v3.0），v2.0 归档 `docs/importance-rubric-v2.0.md`；
实现细节见 §23 of `docs/information-weight-system.md`。**99 tests OK**。
以下为 W 形成过程的历史记录（当时“不改 importance”等表述已被本段取代）：

目标：在 v2.0 importance 之外，再建一把长期价值投资者的“信息权重”尺：
政治经济学主干 + 巴菲特（所有权/护城河/所有者盈余）、芒格（反证/生存/机会成本）、
林奇（单位经济/成长故事）、达利欧（经济机器/可信度加权）。详见
`docs/information-weight-system.md`。

- 定义：**一条新增可验证事实，经过政治经济结构 P → 宏观机器 M → 行业利润池 I →
  企业微观 F → 长期内在价值，还剩多少更新长期判断的证据力**。
- v0.2 公式：`W=100×(0.30P+0.15M+0.20I+0.25F+0.10D)/4`，再按硬闸门封顶；
  E 只做证据闸门/置信，**能力圈 K 是个人变量，不进入通用 W**。
  W 带：W4≥75 / W3≥55 / W2≥35 / W1≥15 / W0；低 E/D 封 W1、无微观锚点封 W2、
  red flag 单列不排序。
- v0.1 的 E×K 双乘数把 54/60 压成 W0；v0.2 改为 W=基础分、E 只闸门、K 独立。
- **2026-12-15 晚检查发现两个验证污染并修了**：初版60条里4条与文档§11示例重复
  （示例泄漏）；同批模型引用“第1条”导致 R167 被误判W0（同批串扰）。现在
  `build_system_prompt` 只取 §0–§10，并加“每条独立”条款。
- 清洗后（去示例、未加独立性）：W0 17/W1 34/W2 8/W3 1，Spearman(v2)=.55；
  同 prompt 复测 W带一致 91.7%、Spearman .97。加独立性后 W0 12/W1 36/W2 11/W3 1，
  与上一版一致 85%、Spearman .88。**单遍 W 带不够稳；接线上前需多遍平均/人工复核。**
- shadow 钩子已接入：`utils/information_weight_shadow.py` + scheduler 的
  `_analyze_information_weight_shadow`（只写 `output/information_weight/`；本地
  config 已 enabled=true，max_items=50；example 默认 false）。一次真实单条 smoke
  命中 W3、usage 5973 in / 88 out、约 ¥0.062，报告已删除（不把 smoke 冒充真数据）。
- **第一次人工复核（用户，20/20，已补R291）**：完全一致 15/20=75.0%，±1档内
  19/20=95.0%，二次加权 kappa .767；5条分歧=用户上调4条（R068/R230/R192→W3、
  R096→W1）、下调1条（R162→W1）。信号是高层战略/系统性风险被模型低估、官方新
  表态闸门可能过严、行情综述不应因顺带提及Fed决议升W2。细节见
  `analysis/info_weight/review_summary.md`；下一步只改prompt锚点做v0.3对照。
- **v0.3 prompt-only 候选已跑（未上线）**：人工20条完全一致 15→18/20，
  ±1档内 19→20/20；60条 W0 13/W1 31/W2 13/W3 3（改带11/60）；残余 R230 W2(用户W3)、
  R162 W0(用户W1)。候选是看这20条 dev 写的，不能当泛化。
- **unseen holdout 盲评（20条）否决 v0.3**：v0.2 完全一致 13/20=65%、v0.3 10/20=50%
  （±1档均20/20；quadratic kappa .764 vs .629）。v0.3 在 holdout 改3条（R133/R289/R270）
  全错、修复 dev 分歧0/7 → **废弃 v0.3，保持 v0.2 shadow**。v0.2 两次核对
  28/40=70% 完全一致、39/40 ±1档；带级精确一致仍不稳，只作参考，不回写 importance。
- **40条误差分析**：12错中10错为模型判低（W2 16 vs用户12、W3 1 vs用户6）；5%权重
  网格/阈值搜索样本内精确率仍≤28/40；同维度 R133/R187 用户W2/W3、R192/R140
  用户W3/W2 → 是“顶层战略/基础制度”类别缺口，不是权重。详见
  `analysis/info_weight/error_analysis_40.md`。
- **用户澄清两把尺**（影响广度 + 决策层级）→ v0.4 prompt候选：40条精确仍28/40，
  ±1升至40/40；修对R068/R192/R096/R187/R193、改错5条；W3 1→4（用户6）。
  不采用，shadow仍v0.2；下一步在第二批新holdout验证。
  详见 `analysis/info_weight/v04_candidate_report.md`。
- **B/L单独探测**：B与人工W Spearman .36、L .55；B≥3&L≥3的10条仍混有
  W3/W2/W1/W0(5/3/1/1)，R088与R230的B/L同为3/3但用户W2/W3 → 两把尺必要
  不充分，不能直接加权。详见 `analysis/info_weight/breadth_level_probe_report.md`。
- **第二批 unseen holdout 盲评**：v0.2 完全一致 9/20=45%、v0.4 9/20=45%
  （±1：18/20 vs 19/20；kappa .361 vs .500）；两版均未给 W3（用户2条）。
  v0.4 改5条净增0 → **未优于v0.2，v0.4归档未采用，shadow保持v0.2**。
  三批60条合计：v0.2/v0.4 精确均37/60=61.7%，±1 57/60 vs59/60。
  详见 `analysis/info_weight/holdout2_summary.md`。
- **自主训练/寻优**：给 confirm2 全量补标得到300条 v0.2 LLM教师W；训练 bge+Qwen3
  语义学生（5折CV教师一致67.6%），但人工59条仅20/59（v0.2 36/59）→ 否决；
  五维calibrator/权重网格/阈值搜索最高约37/59，无稳定提升。**最终仍用 v0.2 clean
  prompt+规则；训练脚本、模型与报告留档在 `analysis/info_weight/semantic/`。**
- **importance 数据对接完成**：`NewsItem` 新增 `info_weight/info_weight_band/
  info_weight_reason`；scheduler 在 benefits 后、Excel 前跑 W shadow 并写回 SQLite
  三列（自动迁移）+ JSONL；raw/processed/JSONL转换报表在存在W时输出“信息权重”列；
  排序 `importance → info_weight → publish_time`（v0.12.19 时 W 只做次级键；
  **此口径已被 v0.14.0 的 W 主判定取代**）；缺 key/shadow失败时字段为空、不阻断主流程。
- `utils/information_weight.py` 共享核心 + 8 core 单测；4 评分器单测 + 5 对接单测
  + W映射/scheduler批量实时/fallback 测试，**99 tests OK**。`information_weight.enabled`
  在本地与 example 均 true、min/max=0；`weights_YYYYMMDD.jsonl` 保留为 W 审计。
  仍无行情验证/多评审一致；`analysis/info_weight/` 有全部产物。
