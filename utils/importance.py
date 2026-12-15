"""
重要性等级：标签、颜色与可审计的规则评分。

设计目标：
- 所有源共用一套 1~5 星标签和颜色，避免“1=非常重要、3=次要”这类反序；
- 每个源仍保留自己的原生字段映射，但必须返回一条可读的判定依据
  （写进 NewsItem.importance_reason / JSONL），方便回溯“为什么是 N 星”；
- 关键词只做有限加权，不把“最新/刚刚”这类时效词当成重大性。

注意：这里只是“源字段映射 + 有限关键词”的兼容层与标签/颜色表。
当前重要性主判定已是 **Rubric v3.0（信息权重 W）**，见 `utils/importance_rubric.py`
与 `docs/importance-rubric.md`；`utils/rubric_v1.py` 只在 W 不可用时 fallback。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, List, Tuple

from models import Importance


# 统一标签与颜色（1 最低，5 最高）
LABELS = {
    0: "红旗",
    1: "普通",
    2: "一般",
    3: "重要",
    4: "重大",
    5: "超级",
}

# Excel 填充色：低等级偏绿，高等级偏红
COLORS = {
    0: "FF9999",
    1: "E2EFDA",
    2: "FFF2CC",
    3: "FFE699",
    4: "F8CBAD",
    5: "FFC7CE",
}


@dataclass(frozen=True)
class ImportanceDecision:
    """一次重要性判定的结果：等级 + 可读依据。"""

    level: int
    reason: str


def label(level: Any) -> str:
    """把 1~5 转成中文标签；未知值返回“未知”。"""
    try:
        return LABELS.get(int(level), "未知")
    except (TypeError, ValueError):
        return "未知"


def color(level: Any) -> str:
    """把 1~5 转成 Excel 填充色；未知值返回白色。"""
    try:
        return COLORS.get(int(level), "FFFFFF")
    except (TypeError, ValueError):
        return "FFFFFF"


def to_int(raw: Any, default: int = 0) -> int:
    """宽松转整数：兼容数字、数字字符串、布尔值；失败返回 default。"""
    if raw is None:
        return default
    if isinstance(raw, bool):
        return int(raw)
    if isinstance(raw, str):
        text = raw.strip().lower()
        if text in ("true", "yes", "y"):
            return 1
        if text in ("false", "no", "n", ""):
            return 0
    try:
        return int(float(str(raw).strip()))
    except (TypeError, ValueError):
        return default


def _base_reason(source: str, field: str, raw: Any, level: int,
                 note: str = "") -> str:
    text = f"{source} {field}={raw!r} → {level}星（{label(level)}）"
    if note:
        text += f"；{note}"
    return text


def _keyword_boost(level: int, title: str, keywords: Iterable[str],
                   cap: int) -> Tuple[int, str]:
    """
    标题关键词加权：只升到 cap，不降级；返回 (新等级, 依据)。
    """
    hits: List[str] = [k for k in keywords if k and k in (title or "")]
    if not hits:
        return level, ""
    if level < cap:
        return cap, f"标题命中 {'/'.join(hits)} → 提升到 {cap}星（{label(cap)}）"
    return level, f"标题命中 {'/'.join(hits)}（已≥{cap}星，不再提升）"


# ---------------------------------------------------------------------------
# 各数据源的映射表（保持原有等级行为，只把“依据”显式化）
# ---------------------------------------------------------------------------

JIN10_TABLE = {
    0: Importance.NORMAL,
    1: Importance.IMPORTANT,
    2: Importance.MAJOR,
    3: Importance.SUPER,
}

CLS_TABLE = {
    0: Importance.NORMAL,
    1: Importance.IMPORTANT,
    2: Importance.MAJOR,
    3: Importance.SUPER,
}

EASTMONEY_TABLE = {
    1: Importance.NORMAL,
    2: Importance.NORMAL,
    3: Importance.IMPORTANT,
}

GELONGHUI_TABLE = {
    0: Importance.NORMAL,
    1: Importance.NORMAL,
    2: Importance.IMPORTANT,
    3: Importance.MAJOR,
    4: Importance.SUPER,
}

THS_TABLE = {
    0: Importance.NORMAL,
    1: Importance.NORMAL,
    2: Importance.IMPORTANT,
    3: Importance.MAJOR,
    4: Importance.SUPER,
}

EASTMONEY_KEYWORDS = ["重磅", "突发", "刚刚", "最新", "证监会", "央行", "国务院"]
STCN_KEYWORDS = ["重磅", "突发", "证监会", "央行", "国务院", "政治局"]

CLS_LETTERS = {"A": 2, "B": 1, "C": 0, "D": 0}


def score_jin10(raw: Any) -> ImportanceDecision:
    """金十：important 0/1/2/3 → 2/3/4/5。"""
    raw_int = to_int(raw, 0)
    level = int(JIN10_TABLE.get(raw_int, Importance.NORMAL))
    return ImportanceDecision(level, _base_reason("金十数据", "important", raw, level))


def _cls_raw_level(raw: Any) -> Tuple[int, str]:
    """财联社 level 归一：数字原样，字母 A/B/C/D 映射到 2/1/0/0。"""
    if raw is None:
        return 0, "默认"
    if isinstance(raw, bool):
        return int(raw), "布尔值"
    if isinstance(raw, (int, float)):
        return int(raw), "数字"
    text = str(raw).strip().upper()
    if text in CLS_LETTERS:
        return CLS_LETTERS[text], "字母"
    try:
        return int(float(text)), "数字"
    except (TypeError, ValueError):
        return 0, "无法识别"


def score_cls(raw: Any, is_top: bool = False, is_red: bool = False) -> ImportanceDecision:
    """财联社：level + is_top/is_red（两者都会把原生等级抬到 2，即 4 星）。"""
    raw_int, kind = _cls_raw_level(raw)
    level = int(CLS_TABLE.get(raw_int, Importance.NORMAL))
    reason = _base_reason("财联社", "level", raw, level, note=f"{kind}等级")
    if is_top or is_red:
        boosted = int(CLS_TABLE[2])  # 4 星
        if boosted > level:
            level = boosted
            reason += f"；is_top={bool(is_top)} is_red={bool(is_red)} → 提升到 {level}星"
        else:
            reason += f"；is_top={bool(is_top)} is_red={bool(is_red)}（不再提升）"
    return ImportanceDecision(level, reason)


def score_eastmoney(newstype: Any, title: str) -> ImportanceDecision:
    """东方财富：newstype 1/2→2、3→3；标题关键词最高抬到 3。"""
    raw_int = to_int(newstype, 1)
    level = int(EASTMONEY_TABLE.get(raw_int, Importance.NORMAL))
    reason = _base_reason("东方财富", "newstype", newstype, level)
    level, note = _keyword_boost(level, title, EASTMONEY_KEYWORDS, int(Importance.IMPORTANT))
    if note:
        reason += f"；{note}"
    return ImportanceDecision(level, reason)


def score_gelonghui(raw: Any) -> ImportanceDecision:
    """格隆汇：level 0/1→2、2→3、3→4、4→5。"""
    raw_int = to_int(raw, 0)
    level = int(GELONGHUI_TABLE.get(raw_int, Importance.NORMAL))
    return ImportanceDecision(level, _base_reason("格隆汇", "level", raw, level))


def score_ths(raw: Any, field: str = "importance") -> ImportanceDecision:
    """同花顺：importance/level/priority/isImportant 0/1→2、2→3、3→4、4→5。"""
    if isinstance(raw, bool):
        raw_int = 3 if raw else 1
        note = "布尔值"
    else:
        raw_int = to_int(raw, 0)
        note = ""
    level = int(THS_TABLE.get(raw_int, Importance.NORMAL))
    return ImportanceDecision(level, _base_reason("同花顺", field, raw, level, note=note))


def score_stcn(is_red: Any, is_top: Any, title: str) -> ImportanceDecision:
    """证券时报：isRed→3、isTop→4；标题关键词最高抬到 3。"""
    red = to_int(is_red, 0)
    top = to_int(is_top, 0)
    level = int(Importance.NORMAL)
    details = []
    if red:
        level = int(Importance.IMPORTANT)
        details.append("isRed 命中")
    if top:
        level = int(Importance.MAJOR)
        details.append("isTop 命中")
    reason = f"证券时报 isRed={red} isTop={top} → {level}星（{label(level)}）"
    if details:
        reason += "；" + "；".join(details)
    level, note = _keyword_boost(level, title, STCN_KEYWORDS, int(Importance.IMPORTANT))
    if note:
        reason += f"；{note}"
    return ImportanceDecision(level, reason)


def score_record(source: str, raw_data: Any, title: str = "") -> ImportanceDecision:
    """
    根据已归档的 JSONL/DB 记录重算判定依据。

    仅用于“回填/审计”，不改变历史等级；调用方可对比 level 与历史值。
    """
    raw = raw_data if isinstance(raw_data, dict) else {}

    if source == "jin10":
        value = raw.get("data", {}).get("important", 0) or raw.get("important", 0)
        return score_jin10(value)
    if source == "cls":
        value = raw.get("level")
        if value is None:
            value = raw.get("importance") or raw.get("type") or 0
        return score_cls(value, bool(raw.get("is_top")), bool(raw.get("is_red")))
    if source == "eastmoney":
        return score_eastmoney(raw.get("newstype", 1) or 1, title)
    if source == "gelonghui":
        return score_gelonghui(raw.get("level", 0))
    if source == "ths":
        field = "importance"
        value = 0
        for key in ("importance", "level", "priority", "isImportant"):
            v = raw.get(key)
            if v not in (None, 0, ""):
                field, value = key, v
                break
        return score_ths(value, field=field)
    if source == "stcn":
        return score_stcn(raw.get("isRed") or 0, raw.get("isTop") or 0, title)

    return ImportanceDecision(
        int(Importance.NORMAL),
        f"{source or '未知源'} 无映射规则 → 2星（{label(Importance.NORMAL)}）",
    )
