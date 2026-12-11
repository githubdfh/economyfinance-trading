"""
类型 5 档 Rubric v1（规则初判，用于测试集/后续评分代码）。

这是按 Rubric v1.0 定稿口径实现的轻量分类器：
- 5 国家政策 / 4 行业相关 / 3 单个公司公告 / 2 稍微有新内容 / 1 废话汇总外国假设；
- 优先级 5>4>3>2>1；
- 只用于测试/辅助，不替代人工复核。
"""
from __future__ import annotations

import re
from dataclasses import dataclass

RUBRIC_VERSION = "type5-v1.4"

NATIONAL_ACTORS = [
    "国务院", "中共中央", "中央", "央行", "中国人民银行", "证监会", "财政部",
    "发改委", "工信部", "商务部", "住建部", "能源局", "卫健委", "市场监管总局",
    "金融监管总局", "外汇局", "银保监会", "国常会", "政治局",
]
POLICY_WORDS = [
    "政策", "规定", "办法", "通知", "意见", "规划", "条例", "改革", "监管",
    "制度", "降准", "降息", "加息", "利率", "逆回购", "MLF", "公开市场",
    "征求意见", "印发", "出台", "部署", "会议",
    "允许量", "配额", "进口", "出口", "反倾销", "立案", "调查", "规则",
]
ROUTINE_CB = ["逆回购", "MLF", "公开市场", "国库现金", "流动性投放", "操作"]
RATE_POLICY = ["降准", "降息", "加息", "政策利率", "利率调整"]
WORK_MEETING = ["工作", "扩大会议", "部署", "调度", "座谈", "视频会议"]

LOCAL_WORDS = ["省", "市", "自治区", "地方", "县", "区"]
INDUSTRY_WORDS = [
    "行业", "产业", "补贴", "准入", "产能", "供需", "价格", "协会", "论坛",
    "展会", "规划", "产业链", "制造业",
]
COMPANY_WORDS = [
    "公告", "回购", "派息", "分红", "合同", "中标", "业绩", "减持", "增持",
    "立案", "问询", "收购", "并购", "重组", "股东", "项目", "投产", "扩产",
    "投建", "签署", "订单", "中标", "子公司", "新设", "设立", "持股",
    "持仓", "股份", "股权", "增资",
]
SUMMARY_WORDS = [
    "汇总", "盘点", "回顾", "早报", "晚报", "盘前", "一周", "本周", "公告精选",
    "一览", "综述", "全景", "透视", "收盘", "行情", "要点",
]
ASSUMPTION_WORDS = [
    "预计", "预测", "前瞻", "展望", "研报", "观点", "认为", "可能", "如果",
    "假设", "预期", "估计", "建议", "看好", "推荐",
]
FOREIGN_WORDS = [
    "美国", "欧洲", "日本", "韩国", "朝鲜", "俄罗斯", "乌克兰", "中东", "伊朗",
    "以色列", "沙特", "特朗普", "美联储", "欧洲央行", "日本央行", "英国",
    "法国", "德国", "印度", "越南", "外媒", "海外",
    "印尼",
    "哥伦比亚", "黎巴嫩", "卡塔尔", "阿曼", "欧盟",
    "纽约", "伦敦", "芝加哥",
]
WAR_WORDS = ["战争", "打击", "袭击", "遭袭", "枪击", "导弹", "制裁", "冲突", "爆炸", "军事", "空袭"]
PURE_MARKET = ["收盘", "开盘", "低开", "高开", "涨", "跌", "指数", "夜盘", "行情"]
PRICE_MOVE_RE = re.compile(
    r"(?:涨|跌)(?:超|逾|近|约|幅)?\s*\d+(?:\.\d+)?%|涨停|跌停"
)
PRICE_EVENT_WORDS = [
    "公告", "业绩", "合同", "中标", "订单", "回购", "增持", "减持", "收购",
    "并购", "重组", "投产", "扩产", "签署", "项目", "立案", "问询", "分红",
    "派息", "股权", "增资", "新设", "设立", "合作", "获批", "发布", "政策",
    "印发", "出台", "催化", "宣布", "上市", "IPO", "新股", "中签",
    "提示", "风险", "财报", "超预期", "起诉", "法庭", "推出", "局势",
    "升级", "协议", "突破", "供应", "需求", "数据", "统计", "报告",
    "亿美元", "亿元", "投资", "季报", "年报", "中报", "快报",
    "FDA", "检查", "缺陷", "研究", "生产", "交付", "季度", "财季",
    "评级", "下调", "上调", "目标价", "事故", "叶片", "每股收益",
    "预期", "油价", "原油", "随着",
    "监管函", "监管", "披露", "关联交易",
]
PRICE_MARKET_CONTEXT = [
    "A股", "港股", "美股", "中概股", "股市", "个股", "股价",
    "ETF", "股指期货", "沪指", "深证", "创业板", "科创板", "沪深",
    "恒生", "道琼斯", "纳斯达克",
]
PRICE_NON_EVENT_WORDS = [
    "专访", "对话", "表示", "称", "认为", "观点", "解读", "展望", "预计",
    "透露", "要求", "暂停", "报道", "知情人士", "消息人士", "记者", "采访",
    "调研", "榜单", "牛股", "涨幅榜", "复盘",
]
PRICE_SEVERE_EVENT_WORDS = [
    "事故", "立案", "监管", "缺陷", "目标价", "评级", "调查", "处罚",
    "违法", "退市", "ST", "问询", "诉讼", "起诉", "停产", "召回",
    "爆炸", "导弹", "袭击", "战争", "制裁",
]
PRICE_YIDONG_ALLOW_WORDS = ["业绩", "指引", "营收", "每股收益", "EPS", "盈利"]
SUMMARY_EVENT_WORDS = [
    "业绩", "财报", "评级", "目标价", "收购", "并购", "合作", "订单",
    "合同", "事故", "立案", "监管", "缺陷", "IPO", "上市", "回购",
    "减持", "增持", "公告", "政策", "协议", "签署", "推出",
    "季报", "年报", "中报",
]
INDUSTRY_IMPACT = ["全行业", "行业格局", "行业供需", "行业价格", "产能出清", "重塑", "全面影响"]
MAJOR_FOREIGN = ["美国", "欧洲", "欧盟", "日本", "英国", "法国", "德国", "美联储", "欧洲央行", "日本央行"]
CHINA_STRONG_ACTORS = [
    "国务院", "中共中央", "中央", "证监会", "财政部", "发改委", "工信部",
    "商务部", "住建部", "能源局", "卫健委", "市场监管总局", "金融监管总局",
    "外汇局", "银保监会", "国常会", "政治局",
]
COMPANY_PREFIX = re.compile(r"^([*A-Za-z0-9\u4e00-\u9fa5]{2,14})[：:]")


@dataclass
class RubricResult:
    level: int
    rule: str
    reason: str
    confidence: str  # high / medium / low


def _hit(text: str, words: list[str]) -> str | None:
    return next((w for w in words if w and w in text), None)


def _foreign(text: str) -> str | None:
    return _hit(text, FOREIGN_WORDS)


def _is_summary(text: str) -> str | None:
    return _hit(text, SUMMARY_WORDS)


def _is_company(text: str) -> str | None:
    return _hit(text, COMPANY_WORDS)


def _is_industry(text: str) -> str | None:
    return _hit(text, INDUSTRY_WORDS)


def _is_intraday_price_move(text: str, title: str = "") -> bool:
    """判断是否只是交易时段的个股/板块涨跌幅快讯。"""
    if not PRICE_MOVE_RE.search(text or ""):
        return False
    # 方案 C：标题明确是“异动”快讯时，业绩/指引/回购等非监管事件仍按纯行情；
    # 但事故/立案/监管/缺陷/目标价/评级等实质事件不放过。
    if _is_yidong_price_flash(text, title):
        return True
    # 必须有股票/股价等市场语境，避免把“英伟达涨28%”等产业价格误判
    if not _hit(text, PRICE_MARKET_CONTEXT):
        return False
    # 有真实公司事件/政策时，不能按纯行情降级
    if _hit(text, PRICE_EVENT_WORDS):
        return False
    # 访谈/观点/解读不是行情快讯
    if _hit(text, PRICE_NON_EVENT_WORDS):
        return False
    return True


def _is_yidong_price_flash(text: str, title: str) -> bool:
    """方案 C：异动快讯 + 业绩/指引，且无监管/事故类严重事件。"""
    return bool(
        "异动" in (title or "")
        and PRICE_MOVE_RE.search(title or "")
        and _hit(text, PRICE_MARKET_CONTEXT)
        and _hit(title or "", PRICE_YIDONG_ALLOW_WORDS)
        and not _hit(text, PRICE_SEVERE_EVENT_WORDS)
    )


def _company_prefix(title: str) -> str | None:
    """识别“公司名：公告内容”结构；高管表态/观点不算公司公告。"""
    m = COMPANY_PREFIX.match(title)
    if not m:
        return None
    prefix = m.group(1)
    if prefix in ("金十数据", "金十图示", "金十") or any(k in prefix for k in ("图示", "数据", "快讯")):
        return None
    if any(k in prefix for k in ("总经理", "董事长", "总裁", "CEO", "负责人",
                                 "表示", "称", "认为", "建议", "预计", "展望")):
        return None
    return prefix


def _is_broker(prefix: str | None) -> bool:
    return bool(prefix) and any(k in prefix for k in ("证券", "银行", "基金", "研究", "期货", "保险"))


def _foreign_decision(title: str, full: str, foreign: str) -> RubricResult:
    """外国消息：普通=1；重大央行/新战争=4；外国公司公告=3。"""
    if _is_yidong_price_flash(full, title):
        return RubricResult(1, "个股异动快讯", "异动快讯仅含业绩/指引", "high")
    if PRICE_MOVE_RE.search(full) and _hit(full, PRICE_EVENT_WORDS):
        return RubricResult(
            2, "外国行情+事件",
            f"{foreign} 行情同时含事件 {_hit(full, PRICE_EVENT_WORDS)}",
            "medium",
        )
    assumption = _hit(title, ASSUMPTION_WORDS)
    if assumption and not _hit(full, ["宣布", "决定", "发布", "决议"]):
        return RubricResult(1, "假设/预测", f"命中假设词 {assumption}", "high")

    # 国际大型主权基金/养老金的资产配置变化，按宏观资金流 4
    if (_hit(full, ["主权基金", "养老金", "大型金融机构"])
            and _hit(full, ["减持", "增持", "资产配置", "资金转向", "资金"])):
        return RubricResult(4, "外国大型资金流", f"{foreign} + 大型机构资产配置变化", "medium")

    if _hit(full, WAR_WORDS):
        ongoing = _hit(full, ["持续", "已久", "仍在", "继续"])
        escalation = _hit(full, ["新", "升级", "扩大", "爆发", "首次"])
        if ongoing and not escalation:
            return RubricResult(1, "外国持续冲突", f"{foreign} 冲突已持续，无新升级", "medium")
        # 局部海域/油轮/小型安全事故，且无主权重大表态 → 2
        if (_hit(title, ["油轮", "海域", "局部", "小型", "事故"])
                and not _hit(full, ["主权", "政府", "官方", "国家", "大规模", "升级"])):
            return RubricResult(2, "外国局部冲突", f"{foreign} 局部/小型冲突，无主权重大表态", "medium")
        if _hit(title, MAJOR_FOREIGN) or _hit(full, ["中国", "全球", "油价", "制裁"]):
            return RubricResult(4, "外国地缘", f"{foreign} + 战争/制裁/直接影响", "medium")
        return RubricResult(1, "外国普通冲突", f"{foreign} 冲突，但非主要国家/无直接传导", "medium")

    if (_hit(title, MAJOR_FOREIGN)
            and _hit(title, ["央行", "美联储", "欧洲央行", "日本央行"])
            and _hit(title, ["利率", "加息", "降息", "政策", "决议", "草案", "银行税", "监管"])):
        return RubricResult(4, "外国央行", f"{foreign} 主要央行政策/利率", "medium")

    if _hit(title, COMPANY_WORDS) and _hit(title, ["公司", "集团", "企业", "股份", "公告"]):
        return RubricResult(3, "外国公司公告", f"{foreign} + 公司公告", "medium")

    return RubricResult(1, "外国普通消息", f"{foreign}，无政策/公司/地缘强信号", "medium")


def classify(title: str, content: str = "") -> RubricResult:
    t = (title or "").strip()
    full = f"{t} {(content or '')[:500]}"

    actor = _hit(full, NATIONAL_ACTORS)
    policy = _hit(full, POLICY_WORDS)
    prefix = _company_prefix(t)

    # 1. 外国优先：外国央行/小国/地缘，避免“哥伦比亚央行”被当中国央行
    foreign = _foreign(t)
    if foreign and actor not in CHINA_STRONG_ACTORS:
        return _foreign_decision(t, full, foreign)

    # 公司被监管处罚/立案：优先按单个公司公告，不按“证监会国家政策”
    if prefix and _hit(full, ["证监会", "监管", "立案", "处罚", "警示", "问询", "责令"]):
        return RubricResult(3, "单个公司监管", f"公司 {prefix} 被监管处罚/立案", "high")

    # 2. 国家政策：国家级主体 + 政策词
    if actor and policy:
        # 央行日常操作：逆回购/MLF/公开市场，且不是降准降息等政策调整
        if actor in ("央行", "中国人民银行") and _hit(full, ROUTINE_CB) and not _hit(full, RATE_POLICY):
            return RubricResult(2, "央行日常操作", f"命中 {actor}+{_hit(full, ROUTINE_CB)}，属例行流动性操作", "high")
        # 国家级工作会/部署：没有政策发布/决定，不算 5
        if not _hit(full, ["政策", "印发", "出台", "决定", "发布", "规则", "征求意见",
                           "降准", "降息", "加息"]) and _hit(full, WORK_MEETING):
            return RubricResult(2, "国家工作会/部署", f"{actor} 的工作会/部署，无政策发布", "medium")
        # 地方政策：地方主体 + 行业政策
        if _hit(full, LOCAL_WORDS) and _hit(full, INDUSTRY_WORDS):
            return RubricResult(4, "地方行业政策", f"地方主体+{_hit(full, INDUSTRY_WORDS)}，按行业相关", "medium")
        return RubricResult(5, "国家政策", f"命中国家级主体 {actor} + 政策词 {policy}", "high")

    # 方案 C：异动 + 业绩/指引，优先于汇总/公司规则
    if _is_yidong_price_flash(full, t):
        return RubricResult(
            1, "个股异动快讯",
            "异动快讯仅含业绩/指引，无监管/事故类事件",
            "high",
        )

    # 3. 假设/预测
    assumption = _hit(t, ASSUMPTION_WORDS)
    if assumption and not (prefix and not _is_broker(prefix)):
        return RubricResult(1, "假设/预测", f"命中假设词 {assumption}", "high")

    # 4. 汇总：含更高类型则升，否则 1
    summary = _is_summary(full)
    if summary:
        summary_event = _hit(full, SUMMARY_EVENT_WORDS)
        if summary_event:
            return RubricResult(
                2, "汇总含事件",
                f"汇总词 {summary} + 事件 {summary_event}",
                "medium",
            )
        if _hit(full, ["首次", "印发", "出台", "发布"]) and (_hit(full, NATIONAL_ACTORS) or _hit(full, INDUSTRY_WORDS)):
            return RubricResult(5 if _hit(full, NATIONAL_ACTORS) else 4,
                                "汇总含政策", f"汇总命中 {summary}，但含首次政策披露", "low")
        if _hit(full, ["首次", "公告称", "公告"]) and _is_company(full):
            return RubricResult(3, "汇总含公司公告", f"汇总命中 {summary}，但含公司公告", "low")
        return RubricResult(1, "汇总/回顾", f"命中汇总词 {summary}，无新增事实", "high")

    # 4.5 纯交易时段涨跌幅：只报价格变化，没有公司事件/政策
    if _is_intraday_price_move(full, t):
        return RubricResult(
            1, "个股涨跌幅快讯",
            "仅报交易期间个股/板块涨跌幅，无新增公告或政策",
            "high",
        )

    # 5. 单个公司公告（含项目/扩产、公司名前缀）
    if prefix:
        if _hit(full, INDUSTRY_IMPACT):
            return RubricResult(4, "公司事件影响行业", f"{prefix} + 行业影响词", "low")
        return RubricResult(3, "单个公司公告", f"公司名前缀 {prefix}", "medium")

    company = _is_company(full)
    if company:
        if _hit(full, INDUSTRY_IMPACT):
            return RubricResult(4, "公司事件影响行业", f"命中公司公告 {company} + 行业影响词", "low")
        return RubricResult(3, "单个公司公告", f"命中公司公告词 {company}", "high")

    # 6. 行业相关
    industry = _is_industry(full)
    if industry:
        price_word = _hit(title, ["价格", "涨价", "上涨", "下跌", "供需"])
        if price_word:
            return RubricResult(4, "行业价格变化", f"命中行业价格词 {price_word}", "medium")
        if _hit(full, ["论坛", "展会", "会议", "数据", "统计", "协会"]):
            return RubricResult(2, "行业例行/活动", f"命中行业词 {industry}，但为例行/活动", "medium")
        return RubricResult(4, "行业相关", f"命中行业词 {industry}", "medium")

    # 7. 纯行情
    market = _hit(t, PURE_MARKET)
    if market and not _is_company(full) and not _is_industry(full):
        event = _hit(full, PRICE_EVENT_WORDS) or _hit(full, PRICE_NON_EVENT_WORDS)
        if event:
            return RubricResult(
                2, "行情+事件",
                f"命中行情词 {market}，但同时含事件/说明 {event}",
                "medium",
            )
        return RubricResult(1, "纯行情", f"命中行情词 {market}，无实质事件", "high")

    # 8. 默认：有新增事实
    return RubricResult(2, "一般新内容", "未命中政策/行业/公司/汇总/假设强信号，按一般新内容", "low")
