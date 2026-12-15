"""信息权重体系 v0.2 的纯函数核心（离线/影子用；不影响线上 importance）。

- 评分规则 prompt 冻结在 `prompts/information_weight_v0.2.md`（验证时的 §0–§10 原文）；
  `docs/information-weight-system.md` 是可精简的设计说明，不再直接拼进 prompt。
- W = 100×(0.30P+0.15M+0.20I+0.25F+0.10D)/4，E 只做闸门，K 是个人适配、不进通用 W。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROMPT_DOC = ROOT / "prompts" / "information_weight_v0.2.md"
WEIGHT_VERSION = "v0.2"
VALID_DIMENSIONS = "pmifdek"
BANDS = ("W0", "W1", "W2", "W3", "W4")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def build_system_prompt() -> str:
    """用冻结的 §0–§10 规则文件生成评分 prompt（防止文档精简改变已验证 prompt）。"""
    doc = PROMPT_DOC.read_text(encoding="utf-8").rstrip() + "\n"
    preamble = """你是离线信息权重打样员。下面给出《信息权重体系 v0.2》的评分规则。请严格按该体系给每条资讯打分，不参考别的评分，也不要自行增加规则。

必须先做闸门，再打分：
1. has_new_fact：本条资讯的新闻点有没有新增、可验证的事实？没有填 false（后续 W=0）。
   正文里“消息面上”引自昨日/此前公告、旧数据、旧新闻的，只是背景，不算本条新事实；
   官员回应/评论别人已发布的政策，也只是表态。只有行情+旧闻 → false。
2. micro_anchor：能否指出至少一个受影响的价格/量/成本/资本/规则变量？不能填 false（后续）
3. red_flag：杠杆/流动性危机、造假/审计异常、实控人诚信、退市/永久损失、不可逆制裁/国有化等，true 表示先调查不排序；否则 false。
4. 按文档的 0-4 锚点给 P M I F D E K：
   - P 政治经济结构（30%）：规则/权利/利益/分配变化，不是“有政策”三个字；
   - M 宏观机器（15%）：经过哪个宏观变量/政策反应函数，不是宏观预测；
   - I 行业利润池（20%）：供需/价格/成本/准入/议价权/集中度；
   - F 企业微观基础（25%）：收入、销量、毛利、成本、CAPEX、ROIC、现金流、资本配置、治理；
   - D 耐久（10%）：0 一次性 / 1 <1年 / 2 1–3年 / 3 >3年 / 4 永久；
   - E 证据（0-4）：0 传闻 / 1 单一媒体 / 2 公告或行业数据 / 3 正式文件、审计、原始数据 / 4 多源独立验证；
   - K 能力圈（0-4）：0 解释不了 / 1 只懂概念 / 2 懂行业和会计 / 3 能写清单位经济和风险 / 4 长期跟踪。
5. why 用不超过 60 个汉字，说明“事实 + 传导 + 为什么这些分”。不要写投资建议。
6. 评分规则中的示例只是说明分法；不要复用它们的分数。某条信息如果不在能力圈内，K 低即可，不要自行把 F 等改高。
7. **每条独立评分**：只看本条 title/content。禁止引用其他编号或其他条目的答案，
   也不要因为同批出现相似标题就把它当重复；每条都按自己的文本单独判断。

只输出严格 JSON 对象，不要 Markdown 围栏：
{"results":[{"i":1,"has_new_fact":true,"micro_anchor":true,"red_flag":false,"P":2,"M":3,"I":2,"F":1,"D":2,"E":3,"K":3,"why":"..."}]}
- i 从 1 开始且每条出现一次；
- P/M/I/F/D/E/K 必须是 0-4 的整数；
- 布尔值只能是 true/false。

===== 信息权重体系 v0.2 评分规则开始 =====
"""
    footer = "\n===== 信息权重体系 v0.2 评分规则结束 ====="
    return preamble + doc + footer


SYSTEM_PROMPT = build_system_prompt()
PROMPT_SHA = _sha(SYSTEM_PROMPT + "\n--user--\n" + "json title/content")


def _int4(v):
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if 0 <= n <= 4 else None


def _bool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("true", "1", "yes", "是"):
            return True
        if s in ("false", "0", "no", "否"):
            return False
    return None


def extract_records(raw: str, uids: list[str]) -> dict[str, dict]:
    """解析模型 JSON（用 LLMClient._extract_json），键为传入的 uid。"""
    from utils.llm_client import LLMClient

    data = LLMClient._extract_json(raw)
    entries = data.get("results") if isinstance(data, dict) else data
    out: dict[str, dict] = {}
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        try:
            i = int(entry.get("i"))
        except (TypeError, ValueError):
            continue
        if i < 1 or i > len(uids):
            continue
        fields = {}
        for k in VALID_DIMENSIONS:
            n = _int4(entry.get(k.upper()))
            if n is None:
                fields = None
                break
            fields[k] = n
        if fields is None:
            continue
        hf = _bool(entry.get("has_new_fact"))
        ma = _bool(entry.get("micro_anchor"))
        rf = _bool(entry.get("red_flag"))
        if hf is None or ma is None or rf is None:
            continue
        fields.update({
            "has_new_fact": hf,
            "micro_anchor": ma,
            "red_flag": rf,
            "why": str(entry.get("why") or "").replace("\n", " ")[:300],
        })
        out[uids[i - 1]] = fields
    return out


def band_for(value: float) -> str:
    if value >= 75:
        return "W4"
    if value >= 55:
        return "W3"
    if value >= 35:
        return "W2"
    if value >= 15:
        return "W1"
    return "W0"


def compute_weight(rec: dict) -> dict:
    """v0.2：W=基础分；E/耐久/微观锚点做闸门；K 作为 personal_fit 不进 W。"""
    if not rec["has_new_fact"]:
        return {"base": 0.0, "raw_w": 0.0, "band": "W0",
                "personal_fit_k": rec.get("k", 0)}
    base = 100 * (0.30 * rec["p"] + 0.15 * rec["m"] + 0.20 * rec["i"]
                  + 0.25 * rec["f"] + 0.10 * rec["d"]) / 4
    b = band_for(base)
    cap = b
    if rec["e"] <= 1 or rec["d"] <= 1:
        cap = min(cap, "W1", key=lambda s: int(s[1]))
    if not rec["micro_anchor"]:
        cap = min(cap, "W2", key=lambda s: int(s[1]))
    if rec["red_flag"]:
        cap = "RED"
    return {"base": round(base, 1), "raw_w": round(base, 1), "band": cap,
            "personal_fit_k": rec.get("k", 0)}


def make_result_record(uid: str, item, rec: dict) -> dict:
    """把一条模型评分 + 计算权重组成影子报告记录（不写 importance）。"""
    w = compute_weight(rec)
    return {
        "uid": uid,
        "source": getattr(item, "source", ""),
        "source_name": getattr(item, "source_name", ""),
        "id": getattr(item, "id", ""),
        "title": getattr(item, "title", ""),
        "importance": int(getattr(item, "importance", 0) or 0),
        "weight": w,
        "scores": {k: rec[k] for k in VALID_DIMENSIONS},
        "has_new_fact": rec["has_new_fact"],
        "micro_anchor": rec["micro_anchor"],
        "red_flag": rec["red_flag"],
        "why": rec["why"],
        "version": WEIGHT_VERSION,
    }
