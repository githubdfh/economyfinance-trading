"""重要性 Rubric v3.0：信息权重 W 为唯一主判定。

用户确认的映射（2026-12-15）：
- W0→1星，W1→2星，W2→3星，W3→4星，W4→5星；
- RED 保持独立红旗标记：importance=0、importance_band="RED"，
  不压成普通星级，排序时单独置前；
- 旧 type5-v1.5 / v2.0 规则不再是主判定，只作 W 不可用时的 fallback。

本模块只放纯函数，便于单测和跨 scheduler/Excel/benefit 复用。
"""
from __future__ import annotations

W_BANDS = ("W0", "W1", "W2", "W3", "W4")
BAND_TO_IMPORTANCE = {"W0": 1, "W1": 2, "W2": 3, "W3": 4, "W4": 5}
IMPORTANCE_TO_BAND = {v: k for k, v in BAND_TO_IMPORTANCE.items()}
BAND_LABELS = {
    "W0": "无信息",
    "W1": "留意",
    "W2": "认知",
    "W3": "模型",
    "W4": "重估",
    "RED": "红旗",
    "LEGACY": "旧版回退",
}
RED_BAND = "RED"
LEGACY_BAND = "LEGACY"


def map_w_band_to_importance(band: str) -> int:
    """W档→1–5星；RED→0（红旗，非星级）；未知/回退→0。"""
    return BAND_TO_IMPORTANCE.get(str(band or "").upper(), 0)


def is_red_band(band: object) -> bool:
    return str(band or "").upper() == RED_BAND


def is_red_item(item: object) -> bool:
    """兼容字段：importance_band 优先；旧数据可看 info_weight_band。"""
    return is_red_band(getattr(item, "importance_band", "")) or is_red_band(
        getattr(item, "info_weight_band", "")
    )


def is_red_record(record: dict) -> bool:
    return is_red_band(record.get("importance_band")) or is_red_band(
        record.get("info_weight_band")
    )


def sort_key(item: object) -> tuple:
    """RED 单独置前；其余按 importance→info_weight→时间为降序。"""
    red = is_red_item(item)
    return (
        0 if red else 1,
        -int(getattr(item, "importance", 0) or 0),
        -float(getattr(item, "info_weight", 0) or 0),
        -float(getattr(item, "publish_time", 0) or 0),
    )


def importance_label(level: object) -> str:
    """0 为特殊红旗，不映射成星级。"""
    try:
        n = int(level)
    except (TypeError, ValueError):
        return "未知"
    if n == 0:
        return "红旗"
    return {1: "普通", 2: "一般", 3: "重要", 4: "重大", 5: "超级"}.get(n, "未知")
