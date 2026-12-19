# 核心圣经（CORE BIBLE）

> 最后校准：2026-12-19 · **v0.15.1** · 维护前先读本页；版本细节见 [CHANGELOG](../CHANGELOG.md)，文件归属见 [workspace-inventory](workspace-inventory.md)。

## 1. 铁律（违反会出事）

1. **先测再改**：`python -m unittest discover -q` **103 tests** 全绿才提交；改前先读文件。
2. **发布 = 五件事**：CHANGELOG 顶部版本行 + 总览表 + 详细段、README 版本行、commit、push、tag + GitHub Release。
3. **时区一律 CST**：`NewsItem.publish_datetime` 是唯一入口。
4. **去重预热窗口必须盖住批量窗口**：`seed_hours = max(window/3600, 批量窗口跨度+1)`；否则老稿每轮被重登记、`folded_count` 涨。
5. **折叠必须幂等**：命中 `folded_sources` 已有重复直接 no-op，不重复计数。
6. **LLM 缓存指纹**：`sha1(provider|model|system_prompt|content_high|normal|low)`；改 system prompt/截断参数会全部失效。用户侧紧凑模板不影响指纹。
7. **默认批量窗口**：上一交易日 15:00 → 今日 09:30；周末到当前时刻；09:30 后补抓用 `run_today_window.py`。
8. **API Key 不混用**：Token Plan（`token-plan.*`）用 `QWEN_TOKEN_PLAN_API_KEY`（`sk-sp-`）；`DASHSCOPE_API_KEY`（`sk-`）只打 DashScope。解析：`QWEN_TOKEN_PLAN_API_KEY → TOKEN_PLAN_API_KEY → DASHSCOPE_API_KEY`。
9. **Excel 保护**：被占用存 `_locked_`、行数变少存 `_partial_`、过滤为空不覆盖旧表。
10. **只报实测数字**；数据修复用脚本+核对，不手改 DB；修复后同步 DB/JSONL 并复跑。
11. **canonical = 最完整一篇**：全源先按 `len(content)+len(title)` 降序，再逐条 `handle_message`。
12. **去重不调用 LLM**；线上语义判断靠本地 embedding，LLM 仅离线标注/评测。
13. **改 dedup 规则/阈值必须回测 336 对标注**；Skydive 8 条必须仍折成 1 组。
14. **embedding 缺失/异常必须自动降级**到纯词面，不能弄挂主流程。
15. **`config.yaml` 不入库**（含密钥）；默认值改动同步代码默认、example 与文档。
16. **W 评分 prompt 已冻结**：`prompts/information_weight_v0.2.md`，`PROMPT_SHA=c8461f29934f61f1`；精简设计文档不得改它。
17. **当前重要性只看 W**（Rubric v3.0）：W0→1…W4→5；RED 单列；旧 v1.5/v2.0 只在 W 不可用时 fallback。

## 2. 项目速览

| 项 | 值 |
|---|---|
| 仓库 | <https://github.com/githubdfh/economyfinance-trading> |
| 版本 | **v0.15.1**（2026-12-19） |
| Python | `%FIN_WORKSPACE%\.venv\Scripts\python.exe` |
| 当前标准 | [importance-rubric.md](importance-rubric.md) v3.0；历史 v2.0/v1.1 归档 |
| 入口 | `run_complete.py`、`run_incomplete.py`、`run_significant.py`、`run_today_window.py` |
| 测试 | `python -m unittest discover -q`（103 项） |

核心模块：

- `scheduler.py`：抓取→去重→存库→**W-rubric**→利好分析→导出；实时模式逐条评 W。
- `utils/information_weight.py`：W prompt/公式/闸门；`information_weight_shadow.py`：评分器（保留旧类名）。
- `utils/importance_rubric.py`：W→importance 映射、RED 排序；`rubric_v1.py`：仅 fallback。
- `utils/dedup.py` + `embeddings.py`：去重/折叠；`benefit_analyzer.py` + `llm_client.py`：利好分析。
- `excel_exporter.py` / `jsonl_to_excel.py`：双报表与按天分类；`storage/`：SQLite + JSONL。
- `analysis/rubric_eval/`（v1.5/v2.0 历史评测）、`analysis/info_weight/`（W 复核/训练）。

## 3. 数据流（当前）

```text
6 源 fetch_range（并发）→ 全源按 len(content)+len(title) 降序
  → handle_message：不可读→清洗→语言过滤→dedup.check→SQLite/JSONL 入库（W 判定前先占位）
  → _apply_information_weight_rubric：全部新 canonical 评 W → importance（W0→1…W4→5；RED 单列）
  → benefit_analyzer（LLM、batch 30、并发 8、缓存）→ complete raw/processed
  → jsonl_to_excel（incomplete/significant）→ 漏斗汇总
```

- 并发只在 fetch；dedup/入库顺序处理；批量折叠延迟到 `_flush_folds()`。
- 缓存：LLM 结果按 id 跨运行命中；W 按 `title+content[:500]` 缓存；导出按 JSONL+目标参数签名跳过未变输入。
- `run_complete.py --reanalyze-hours` 只从 DB 回填 LLM 分析，不重新抓取、不改为 W。

## 4. 去重体系（v0.12.17 定版）

`DedupEngine.check()`：`(source,id)` 重复 → `content_hash` → 归一化标题精确 →
近似标题（bigram Jaccard `tj≥.85`，或 `tj≥.60 & cj≥.80`，或 `cj≥.95 & tj≥.30`，数字兼容）→
topic 层（TF-IDF 余弦 `.30`，标题共享罕见英文词 `.22`，同源 `.50`，低 cos 需 4-gram≥`.15`）
→ 本地 embedding `.82` 兜底。

- 336 对 LLM 标注：词面+embedding pair 级 P/R/F1 ≈ **.922/.922/.922**（词面 .933/.868/.900）；
Qwen3-Embedding F1 .933 但 30x 慢；cross-encoder/reranker 无提升 → 不采用。
- 已知天花板：同栏目不同期/预告 vs 实际等语义边界；评测仅 2 天，有轻微过拟合风险。
- 评测资料：`analysis/README.md`、`analysis/dedupe_pairs_*.json`。

## 5. 性能与配置速查

- 无 LLM 空跑：86.3s → **3.2s**（连接复用/增量读/源级并行/页并发/解析缓存/预热+幂等）。
- 含 LLM 的一天约 228s，其中 LLM ~221s（解码受限）；`batch_size=30`、`concurrency=8`。
- bge-small-zh 约 13ms/条；Qwen3-Embedding 约 410ms/条（仅可选）。
- 当前 LLM：`qwen4-max`，Token Plan 端点；`max_tokens=16000`、`enable_thinking=false`、`max_analyze=0`。
- 去重窗口 48h；embedding 模型/库缺失自动退回词面；样例与默认值见 `config.example.yaml`。

环境：`QWEN_TOKEN_PLAN_API_KEY`（User 级，pwsh 工具不继承，需 `[Environment]::GetEnvironmentVariable(...)`）。
常用：`python run_complete.py` / `run_complete.py --reanalyze-hours 24` / `run_today_window.py` /
`python -m utils.cleanup_artifacts --dir output --days 7 --apply`。

## 6. 坑位清单

| 症状 | 真因 | 处置 |
|---|---|---|
| 每轮多平台验证 700 条、folded_count 涨 | 预热 48h < 窗口 79.8h | 预热盖住窗口；折叠幂等 |
| Skydive 8 条未折叠 | 标题改写、旧 canonical 取最短 | topic 层 + 完整度降序；数据已修 8→1 |
| topic 误合并/短稿裂开 | 阈值单一 | 双阈值 0.30/0.22 + 同源/4-gram 闸门 + embedding |
| `401 Invalid API-key` | Key 与端点混用 | 看 `resolve_api_key_with_source` 来源 |
| reranker/Qwen embedding 折腾 | 下载慢/无提升/30x 慢 | 默认仍 bge；可选 `EmbeddingStore.model_path` |
| `.lock` 堆积；旧备份混业务目录 | 锁不删/手工迁移 | `cleanup_artifacts`；新归档只进 `output/archive/` |
| Excel 被占用/行数变少/空产物 | — | `_locked_`/`_partial_`；空不覆盖旧表 |
| 默认窗口空跑 | 09:30 后窗口终止 | `run_today_window.py` |
| GitHub push/tag 失败 | 网络抽风 | 重试 `-c http.lowSpeedLimit=500 -c http.lowSpeedTime=30`；tag 失败可走 Release API 并核对 sha |
| RED 被当成低星/被过滤 | 0 值旧逻辑 | `importance_band=RED`；排序置前、floor/significant 豁免 |
| 文档修改改变了 W 评分 | prompt 曾直接读设计文档 | 已冻结 `prompts/information_weight_v0.2.md`；断言 SHA |
| W 评分卡住/刷 429 | 2267 条全量 W=454 批，SDK 自动重试；Token Plan 配额耗尽 | fail-fast（`max_retries:0`、`max_failures:3`）+ 剩余回退 LEGACY；中断行用 `scripts/repair_pending_importance.py --apply` 回填并重生成报表 |
| W 评分无日志/API 挂起 | 全量 W 长时间跑；HTTP 无超时（连接挂了 8 分钟） | W 请求 `timeout:90`；超时/断连立即中止剩余批；每批增量落盘 + 每10批进度；跳过同端点利好分析 |
| 以为 W4 规则缺失 | 5688条 + 60人工 W4=0 | 机制可达：合成极端6条出3条W4；真实样本无合格事件；3个候选未采用，v0.2/c846不变 |

## 7. 发布流程

```powershell
python -m unittest discover -q          # 103 tests OK
# 更新 CHANGELOG + README 版本行
git add -A; git commit -m "type: ..."; git push origin master
git tag -a vX.Y.Z -m "..."; git push origin vX.Y.Z
# POST /repos/githubdfh/economyfinance-trading/releases {tag_name, name, body}
```

> 发布缺一不算：CHANGELOG（顶部+总览+详细）、README 版本、commit、push、tag+Release。
> 若 tag 推不上，用 Release API 会默认在 HEAD 建 lightweight tag，随后核对 `object.sha == HEAD`。

## 8. 近期里程碑

- **v0.13.0**：v2.0 标准定稿并建立版本基线（现已归档）。
- **v0.14.0**：Rubric v3.0；**W 成为唯一重要性主判定**；全量先 W 后 importance；RED 单列；旧规则仅 fallback。
- **v0.14.1**：工作区收口（annotation 成果入库、日志/旧 JSONL 压缩、过时脚本与中间文件清理）。
- **v0.14.2**：全量文档精简；W prompt 冻结；无业务逻辑改动。
- **v0.14.3**：W 评分 429/配额快速失败；中断待判定行回填 LEGACY 并重生成报表。
- **v0.14.4**：W HTTP 超时/断连立即中止；每批增量落盘 + 进度日志。
- **v0.15.0**：分批 W 回填脚本；5680 条 LEGACY 全量补 W，`LEGACY` 0 条；报表重生成。
- **v0.15.1**：W4 核查（机制可达/真实0）；3个 W4 候选未采用，线上 v0.2 不变。

更早版本与摘要见 [CHANGELOG](../CHANGELOG.md)。

## 9. 还没做 / 下一步

- 去重精度到“词面+小 embedding”天花板；再提升需更大模型/蒸馏，但去重不引入 LLM。
- W 仍为 LLM-only（qwen4-max + v0.2 prompt）；语义学生未过人审门槛；W4 样本缺失；无行情验证。
- 旧 v1.5 fallback 只在 W 不可用时使用；后续可评估是否保留长期。
- 自动清理计划任务；旧日志/旧备份按 `docs/output-layout.md` 约定维护。

## 10. 当前 Rubric v3.0（速查）

W0→1 / W1→2 / W2→3 / W3→4 / W4→5；RED→`importance=0`、独立红旗置前；
`importance_reason` 显示 `W-rubric W3 → 4星` 或 `RED 红旗`；旧规则 fallback 为 `LEGACY`。
公式 `W=100×(0.30P+0.15M+0.20I+0.25F+0.10D)/4`；E/D 低封顶 W1、无 micro_anchor 封顶 W2。
完整定义见 [importance-rubric.md](importance-rubric.md)；证据/训练见 [information-weight-system.md](information-weight-system.md)。
