"""
股票交易信号捕捉系统 - 统一消息模型

所有数据源的新闻/快讯统一归一化为 NewsItem 结构，
便于后续去重、存储、信号分析。
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta, timezone
from enum import IntEnum
from typing import List, Optional


class Importance(IntEnum):
    """重要性等级，统一各源的分级"""
    RED = 0      # 红旗（特殊：非星级，独立标记）
    LOW = 1      # 普通资讯
    NORMAL = 2   # 一般重要
    IMPORTANT = 3  # 重要
    MAJOR = 4    # 重大/重磅
    SUPER = 5    # 超级/历史级


CST = timezone(timedelta(hours=8))


@dataclass
class NewsItem:
    """统一的新闻/快讯消息结构"""

    # === 核心字段 ===
    id: str = ""                    # 源站的原始ID，用于增量去重
    source: str = ""                # 来源标识 (jin10, cls, eastmoney, ...)
    source_name: str = ""           # 来源中文名 (金十数据, 财联社, ...)
    title: str = ""                 # 标题
    content: str = ""               # 正文内容
    url: str = ""                   # 原文链接

    # === 时间 ===
    publish_time: float = 0.0       # 发布时间戳（秒）
    fetch_time: float = 0.0         # 抓取时间戳（秒）

    # === 分类 ===
    category: str = ""              # 分类 (宏观, 行业, 个股, ...)
    channel: str = ""               # 频道/栏目
    importance: int = Importance.NORMAL  # 重要性等级
    # 重要性判定依据（可审计）：例如 "金十数据 important=2 → 4星（重大）"
    importance_reason: str = ""
    importance_band: str = ""   # 新 rubric 档位：W0–W4 / RED / LEGACY
    # 信息权重 W：重要性主判定源（W0–W4 映射 1–5 星；RED 单列；0=未评分）
    info_weight: float = 0.0
    info_weight_band: str = ""
    info_weight_reason: str = ""

    # === 关联标的 ===
    related_stocks: List[str] = field(default_factory=list)   # 关联股票代码（从原文提取）
    tags: List[str] = field(default_factory=list)             # 标签

    # === AI 分析结果 ===
    benefit_stocks: List[dict] = field(default_factory=list)  # AI 分析的利好公司
    # benefit_stocks 格式: [{code, name, reason, score}]
    #   code: 股票代码
    #   name: 公司名称
    #   reason: 利好逻辑
    #   score: 利好程度 1-5

    # === 多平台折叠（同一报道被不同平台重复收录） ===
    # folded_sources 格式: [{source, source_name, url, publish_time, title}]
    folded_sources: List[dict] = field(default_factory=list)
    folded_count: int = 0            # 被折叠的重复条数（含同平台重复）
    is_multi_source: bool = False    # 是否已有 ≥2 个平台报道（多平台验证）

    # === 元数据 ===
    raw_data: dict = field(default_factory=dict)  # 原始数据（调试用）
    is_breaking: bool = False        # 是否突发/快讯
    is_update: bool = False          # 是否更新稿

    # === 计算字段 ===
    content_hash: str = ""           # 内容哈希（用于去重）

    def __post_init__(self):
        if self.fetch_time == 0.0:
            self.fetch_time = time.time()
        if not self.content_hash and (self.title or self.content):
            self.content_hash = self._calc_hash()

    def _calc_hash(self) -> str:
        """基于标题+正文前200字计算哈希，用于跨源去重"""
        text = (self.title + self.content[:200]).strip()
        return hashlib.md5(text.encode("utf-8")).hexdigest()

    @property
    def publish_datetime(self) -> datetime:
        return (
            datetime.fromtimestamp(self.publish_time, CST)
            if self.publish_time
            else datetime.fromtimestamp(0, CST)
        )

    @property
    def importance_label(self) -> str:
        mapping = {
            0: "红旗",
            1: "普通",
            2: "一般",
            3: "重要",
            4: "重大",
            5: "超级",
        }
        return mapping.get(self.importance, "未知")

    @property
    def platforms(self) -> List[str]:
        """报道覆盖的平台（首个为首次收录的平台，其余为折叠进来的平台）"""
        result = [self.source_name or self.source]
        seen = {self.source}
        for f in self.folded_sources:
            sid = f.get("source", "")
            name = f.get("source_name") or sid
            if sid and sid not in seen and name:
                seen.add(sid)
                result.append(name)
        return result

    @property
    def platform_count(self) -> int:
        return len(self.platforms)

    @property
    def multi_source_tag(self) -> str:
        """多平台验证标记，未达到多平台时为空串"""
        return "[M]" if self.is_multi_source else ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["publish_time_str"] = self.publish_datetime.strftime("%Y-%m-%d %H:%M:%S") if self.publish_time else ""
        d["importance_label"] = self.importance_label
        return d

    def brief(self) -> str:
        """一行摘要"""
        # 带日期：批量抓取窗口经常跨自然日，只显示时分秒会混淆来源日期
        ts = self.publish_datetime.strftime("%m-%d %H:%M:%S") if self.publish_time else "?"
        imp = "★" * self.importance
        return f"[{self.source_name}] {ts} {imp} {self.title[:60]}"
