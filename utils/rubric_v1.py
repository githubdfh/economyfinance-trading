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

RUBRIC_VERSION = "type5-v1.5"

NATIONAL_ACTORS = [
    "国务院", "中共中央", "党中央", "全国人大", "全国人大常委会", "全国政协",
    "最高人民法院", "最高人民检察院", "中央政治局", "政治局", "中央经济工作会议",
    "中央金融工作会议", "中央财经委员会", "中央外事工作委员会",
    "国常会", "国务院常务会议", "央行", "中国人民银行", "中国央行", "证监会",
    "中国证监会", "财政部", "发改委", "国家发改委", "国家发展改革委",
    "工信部", "工业和信息化部", "商务部", "住建部", "住房和城乡建设部",
    "能源局", "国家能源局", "卫健委", "国家卫健委", "国家卫生健康委",
    "市场监管总局", "金融监管总局", "外汇局", "国家外汇管理局", "银保监会",
    "国资委", "国务院国资委", "税务总局", "国家税务总局", "海关总署", "外交部",
    "国防部", "农业农村部", "交通运输部", "教育部", "科技部", "民政部", "人社部",
    "自然资源部", "生态环境部", "水利部", "文旅部", "退役军人事务部",
    "应急管理部", "审计署", "统计局", "国家统计局", "医保局", "国家医保局",
    "国家网信办", "中央网信办", "全国妇联", "共青团中央", "全国总工会",
    "体育总局", "民航局", "国家铁路局", "新闻出版署", "药监局", "国家药监局",
    "知识产权局", "国家知识产权局", "林草局", "国家林草局", "国家粮食和物资储备局",
    "国家数据局", "国家移民管理局", "国家疾控局", "国家航天局", "国家原子能机构",
    "中央纪委国家监委", "国家监委",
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
    "持仓", "股份", "股权", "增资", "产能扩张",
]
SUMMARY_WORDS = [
    "汇总", "盘点", "回顾", "早报", "晚报", "盘前", "一周", "本周", "公告精选",
    "一览", "综述", "全景", "透视", "收盘", "行情", "要点", "要闻", "速递",
]
ASSUMPTION_WORDS = [
    "预计", "预测", "前瞻", "展望", "研报", "观点", "认为", "可能", "如果",
    "假设", "预期", "估计", "建议", "看好", "推荐", "有望", "或将",
]
FOREIGN_COUNTRIES = """
日本 韩国 朝鲜 蒙古 越南 老挝 柬埔寨 泰国 缅甸 马来西亚 新加坡 印度尼西亚 印尼
菲律宾 文莱 东帝汶 印度 巴基斯坦 孟加拉国 尼泊尔 不丹 斯里兰卡 马尔代夫
哈萨克斯坦 吉尔吉斯斯坦 塔吉克斯坦 乌兹别克斯坦 土库曼斯坦 阿富汗 伊朗 伊拉克
叙利亚 黎巴嫩 以色列 巴勒斯坦 约旦 沙特阿拉伯 沙特 也门 阿曼 阿联酋
阿拉伯联合酋长国 卡塔尔 巴林 科威特 土耳其 塞浦路斯 格鲁吉亚 亚美尼亚 阿塞拜疆
俄罗斯 乌克兰 白俄罗斯 波兰 捷克 斯洛伐克 匈牙利 罗马尼亚 保加利亚 塞尔维亚
克罗地亚 斯洛文尼亚 波黑 黑山 北马其顿 阿尔巴尼亚 希腊 意大利 西班牙 葡萄牙
法国 德国 荷兰 比利时 卢森堡 瑞士 奥地利 瑞典 挪威 丹麦 芬兰 冰岛 爱尔兰 英国
爱沙尼亚 拉脱维亚 立陶宛 摩尔多瓦 马耳他 摩纳哥 安道尔 列支敦士登 圣马力诺 梵蒂冈
美国 加拿大 墨西哥 巴西 阿根廷 智利 秘鲁 哥伦比亚 委内瑞拉 厄瓜多尔 玻利维亚
乌拉圭 巴拉圭 古巴 危地马拉 洪都拉斯 萨尔瓦多 尼加拉瓜 哥斯达黎加 巴拿马
多米尼加 海地 牙买加 巴哈马 特立尼达和多巴哥 巴巴多斯 伯利兹
埃及 南非 尼日利亚 肯尼亚 埃塞俄比亚 加纳 阿尔及利亚 摩洛哥 突尼斯 利比亚
苏丹 坦桑尼亚 乌干达 赞比亚 津巴布韦 安哥拉 莫桑比克 博茨瓦纳 纳米比亚 塞内加尔
科特迪瓦 喀麦隆 卢旺达 布隆迪 索马里 乍得 尼日尔 马里 布基纳法索 贝宁 多哥
几内亚 塞拉利昂 利比里亚 毛里塔尼亚 冈比亚 佛得角 加蓬 刚果 刚果民主共和国
马达加斯加 毛里求斯 马拉维 莱索托 斯威士兰 厄立特里亚 吉布提 南苏丹 中非共和国
圣多美和普林西比 赤道几内亚 几内亚比绍
澳大利亚 澳洲 新西兰 斐济 巴布亚新几内亚 所罗门群岛 瓦努阿图 萨摩亚 汤加
帕劳 密克罗尼西亚 马绍尔群岛 基里巴斯 瑙鲁 图瓦卢
欧洲 欧盟 欧元区 东盟 中东 北非 非洲 拉美 拉丁美洲 北美 南美 东南亚 南亚
中亚 西亚 东亚 太平洋 大西洋 印度洋 北约 欧佩克 OPEC G20 G7 金砖 二十国集团
""".split()

FOREIGN_MISC = [
    "外媒", "海外", "外电", "外盘", "外围市场", "美媒", "美军", "美方", "美政府",
    "纽约", "华盛顿", "白宫", "五角大楼",
    "美国国会", "参议院", "众议院", "美联储", "欧洲央行", "日本央行", "英国央行",
    "加拿大央行", "澳洲联储", "澳洲央行", "瑞士央行", "瑞典央行", "挪威央行",
    "新西兰联储", "韩国央行", "韩国银行", "印度央行", "印度储备银行", "巴西央行",
    "墨西哥央行", "土耳其央行", "波兰央行", "印尼央行", "俄罗斯央行", "欧洲议会",
    "欧洲委员会", "欧盟委员会", "德国央行", "法国央行", "意大利央行", "西班牙央行",
    "俄方", "俄军", "俄媒", "俄新社", "俄", "乌方", "日方", "日媒",
    "特朗普", "拜登", "沃什", "普京", "泽连斯基", "内塔尼亚胡", "马克龙",
    "斯塔默", "默茨", "梅洛尼", "盖茨", "马斯克", "奥特曼", "贝佐斯", "扎克伯格",
    "黄仁勋", "鲍威尔", "拉加德", "植田和男", "贝利", "麦克勒姆",
    "联合国", "联合国秘书长", "世贸组织", "世界贸易组织", "世界银行",
    "国际货币基金组织", "国际能源署", "国际原子能机构", "国际奥委会", "国际足联",
    "经合组织", "OECD", "IMF", "世界卫生组织", "世卫组织", "亚投行",
    "亚洲开发银行", "国际法院", "国际刑事法院", "红十字国际委员会",
]

FOREIGN_WORDS = FOREIGN_COUNTRIES + FOREIGN_MISC
WAR_WORDS = [
    "战争", "打击", "袭击", "遭袭", "导弹", "制裁", "冲突", "爆炸", "军事",
    "空袭", "击落", "开战", "遇袭", "炮击", "轰炸", "入侵", "交火", "军事行动",
]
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
    "恒生", "道琼斯", "纳斯达克", "标普", "道指", "期指", "板块",
    "WTI", "布伦特", "原油", "黄金", "白银", "富时", "日经", "斯托克",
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
MAJOR_FOREIGN = [
    "美国", "欧洲", "欧盟", "欧元区", "日本", "英国", "法国", "德国", "加拿大",
    "澳大利亚", "澳洲", "新西兰", "瑞士", "瑞典", "挪威", "韩国", "印度", "巴西",
    "墨西哥", "印尼", "印度尼西亚", "土耳其", "沙特", "沙特阿拉伯", "卡塔尔",
    "阿联酋", "伊朗", "以色列", "乌克兰", "俄罗斯", "朝鲜", "巴基斯坦", "南非",
    "美联储", "欧洲央行", "日本央行", "英国央行", "加拿大央行", "澳洲联储",
    "瑞士央行", "韩国央行", "印度央行", "巴西央行", "土耳其央行",
]
CHINA_STRONG_ACTORS = [
    "国务院", "中共中央", "党中央", "全国人大", "全国人大常委会", "证监会",
    "中国证监会", "财政部", "发改委", "国家发改委", "国家发展改革委", "工信部",
    "工业和信息化部", "商务部", "住建部", "能源局", "国家能源局", "卫健委",
    "市场监管总局", "金融监管总局", "外汇局", "银保监会", "国常会", "政治局",
    "中央政治局", "中央经济工作会议", "国资委", "税务总局", "海关总署",
]
CHINA_OFFICIAL_NAMES = [
    "习近平", "李强", "王毅", "何立峰", "赵乐际", "王沪宁", "蔡奇", "丁薛祥",
    "李希", "韩正", "王文涛", "潘功胜", "吴清", "蓝佛安", "郑栅洁", "金壮龙",
    "雷海潮", "唐仁健", "李小鹏", "刘国中", "张国清", "石泰峰", "李干杰",
    "陈文清", "陈希", "陈敏尔", "袁家军", "马兴瑞", "王勇", "王晨", "曹建明",
    "李书磊", "沈跃跃", "刘鹤", "杨洁篪", "王岐山", "周强", "张军", "应勇",
]
INDUSTRY_ASSOCIATION_WORDS = [
    "中证协", "中国证券业协会", "证券业协会", "中国基金业协会", "基金业协会",
    "中国上市公司协会", "上市公司协会", "中国银行业协会", "银行业协会",
    "中国保险行业协会", "保险行业协会", "中国期货业协会", "期货业协会",
    "行业协会", "行业联合会", "行业学会",
]
COMPANY_PREFIX = re.compile(
    r"^([*A-Za-z0-9\u4e00-\u9fa5][*A-Za-z0-9\u4e00-\u9fa5 .&\-]{1,23}?)"
    r"(?:\s*[（(][A-Za-z0-9.\-]{1,12}[）)])?\s*[：:]"
)
PREFIX_BLOCK_WORDS = [
    "图示", "数据", "快讯", "媒体", "新闻", "日报", "晚报", "时报", "通讯社",
    "电视台", "直播", "论坛", "峰会", "会议", "情况", "汇总", "盘点", "行情",
    "开盘", "收盘", "盘前", "盘中", "午盘", "早盘", "尾盘", "异动", "观察",
    "评论", "快评", "社评", "专栏", "研报", "解读", "点评", "预计", "预测",
    "展望", "前瞻", "央行", "联储", "政府", "国务院", "委员会", "组织", "协会",
    "学会", "联合会", "统计局", "法院", "检察院", "警方", "军队", "司令部",
    "总统", "总理", "首相", "部长", "主席", "行长", "官员", "发言人",
    "分析师", "研究员", "策略师", "经济学家", "首席财务官", "CEO", "董事长",
    "总经理", "总裁", "负责人", "首席执行官", "市场消息", "消息人士",
    "知情人士", "路透", "华尔街", "新华社", "新华网", "央视", "财联社",
    "证券时报", "中国证券报", "上海证券报", "经济日报", "澎湃", "第一财经",
    "每日经济新闻", "界面", "新京报", "北京商报", "冲突情况", "秘书长",
    "总干事", "联合国", "世贸组织", "世界贸易组织", "世界银行",
    "国际货币基金组织", "国际能源署", "国际原子能机构",
    "发布", "年报", "季报", "中报", "举行", "召开", "回应", "显示",
    "增长", "下降", "同比", "环比",
]


@dataclass
class RubricResult:
    level: int
    rule: str
    reason: str
    confidence: str  # high / medium / low


def _hit(text: str, words: list[str]) -> str | None:
    return next((w for w in words if w and w in text), None)


def _find_china_actor(text: str) -> str | None:
    """找中国国家级主体；带外国限定语的（美国商务部、加拿大央行）不算。"""
    for actor in sorted(NATIONAL_ACTORS, key=len, reverse=True):
        start = 0
        while True:
            idx = text.find(actor, start)
            if idx < 0:
                break
            pre = text[max(0, idx - 8):idx]
            if not any(f in pre for f in FOREIGN_WORDS):
                return actor
            start = idx + 1
    return None


POLICY_ACTION_RE = re.compile(
    r"印发|出台|发布|公布|修订|废止|审议通过|表决通过|批准|批复|下发|签发|"
    r"公开征求意见|征求意见|施行|生效"
)
POLICY_DOC_WORDS = [
    "办法", "条例", "规定", "规划", "通知", "意见", "决定", "方案", "细则",
    "指南", "规则", "标准", "目录", "清单", "公告", "措施", "准则", "指引",
    "规范", "纲要", "大纲", "计划", "法律", "法规", "政策", "制度", "配额", "反倾销",
]
STRONG_ISSUE_ACTIONS = {
    "印发", "出台", "修订", "废止", "审议通过", "表决通过", "批准", "批复",
    "下发", "签发", "公开征求意见", "征求意见",
}


def _has_policy_issuance(text: str, actor: str | None = None) -> bool:
    """是否有“政策文件被发布/修订/征求意见”的动作，而不是只提到政策二字。

    只在同一句里找动作+文件词；这样“交易尚需证监会批准”不会因别处出现
    “办法/政策”而误升 5 星。
    """
    segments = re.split(r"[。\n；;]", text or "")
    for raw_seg in segments:
        # “新闻发布会/发布会”里的“发布”不是政策发布
        seg = (raw_seg.replace("新闻发布会", "")
               .replace("发布会", "").replace("新闻发布", ""))
        if actor and actor not in seg:
            continue
        for m in POLICY_ACTION_RE.finditer(seg):
            action = m.group(0)
            if action in ("公开征求意见", "征求意见"):
                return True
            tail = seg[m.end():m.end() + 70]
            head = seg[max(0, m.start() - 30):m.start()]
            ctx = head + action + tail
            if any(doc in ctx for doc in POLICY_DOC_WORDS):
                return True
    return False


def _foreign(text: str) -> str | None:
    # “内蒙古”含“蒙古”，不能当成外国
    text = (text or "").replace("内蒙古", "")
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


QUOTE_EVENT_BLOCKERS = [
    "公告", "业绩", "财报", "合同", "中标", "订单", "回购", "增持", "减持", "收购",
    "并购", "重组", "投资", "项目", "投产", "扩产", "政策", "印发", "出台",
    "发布", "批准", "获批", "签署", "协议", "合作", "出口", "进口", "关税",
    "立案", "调查", "处罚", "监管", "问询", "停牌", "复牌", "退市", "上市",
    "IPO", "分红", "派息", "增资", "评级", "目标价", "预计", "预测", "展望",
    "认为", "表示", "称", "直播", "数据", "报告", "统计", "超预期", "认证", "预告",
]


def _is_plain_price_quote(title: str, full: str = "") -> bool:
    """纯行情：有市场语境 + 涨跌幅描述，且没有公司/政策事件。"""
    if not _hit(title, PRICE_MARKET_CONTEXT):
        return False
    if not (PRICE_MOVE_RE.search(title)
            or _hit(title, ["走高", "走低", "收涨", "收跌", "拉升", "跳水"])):
        return False
    if _hit(title, QUOTE_EVENT_BLOCKERS):
        return False
    # 正文前 100 字里的严重事件（如 FDA 检查发现缺陷）也算非纯行情；
    # 但正文稍后提到“调查/评级”等词，不能把整篇行情快讯推翻。
    if full and _hit(full[: max(len(title) + 100, 120)], PRICE_SEVERE_EVENT_WORDS):
        return False
    return True


LOW_VALUE_ANALYST_WORDS = [
    "分析师", "经济学家", "策略师", "研究员", "研报", "研究报告", "快评",
    "社评", "时评", "专栏", "解读", "点评",
]
LOW_VALUE_ACTION_WORDS = [
    "预计", "预测", "展望", "前瞻", "表示", "称", "认为", "可能", "有望",
    "关注", "解读", "点评", "研报", "建议", "看好", "推荐", "目标价", "评级",
]


def _low_value_result(title: str, full: str, prefix: str | None) -> RubricResult | None:
    """券商观点、目标价、快评、直播广告、资金流统计等低信号内容。"""
    if _hit(title, ["正在直播", "直播中", "立即观看", "点击查看", "欢迎点击",
                      "点击此处", "扫码", "下载APP", "欢迎点击查看"]):
        return RubricResult(1, "直播/推广", "直播引导或推广链接，无新增事实", "high")
    if (_hit(title, ["首席执行官", "首席财务官", "首席技术官", "创始人",
                      "高管", "CEO", "CFO"])
            and _hit(title, ["表示", "称", "说", "认为"])
            and not _hit(title, GENERAL_COMPANY_EVENT_WORDS)):
        return RubricResult(1, "高管一般表态", "公司高管一般表态，无新增可验证事实", "medium")
    if _hit(title, ["快评", "社评", "时评", "专栏"]):
        return RubricResult(1, "评论/专栏", "媒体评论/专栏，非新增事实", "high")
    if (("目标价" in title or "评级" in title)
            and _hit(title, ["上调", "下调", "调高", "调低", "调降", "调升", "维持"])
            and "异动" not in title):
        return RubricResult(1, "券商评级", "券商调整目标价/评级，属预测观点", "high")
    if prefix and _is_broker(prefix):
        if not _hit(title, ["公告", "财报", "业绩", "回购", "中标", "合同",
                            "增资", "股东", "董事长", "总经理"]):
            return RubricResult(1, "券商观点", f"券商 {prefix} 的预测/观点", "medium")
    if _hit(title, ["分析师", "经济学家", "策略师", "研究员", "研报", "研究报告"]):
        return RubricResult(1, "分析师观点", "分析师/研报观点，非新增事实", "high")
    if _hit(title, LOW_VALUE_ANALYST_WORDS) and _hit(title, LOW_VALUE_ACTION_WORDS):
        return RubricResult(1, "分析师观点", "分析师/媒体评论或预测，非新增事实", "high")
    if _hit(title, ["融资买入", "融资余额", "融资融券", "南向资金", "北向资金",
                    "主力资金", "龙虎榜", "股东户数"]):
        return RubricResult(1, "资金流统计", "资金流/交易统计，非公司公告或政策", "medium")
    if "ETF" in title and "持仓" in title:
        return RubricResult(2, "ETF持仓数据", "基金持仓例行数据，有新增可验证事实", "medium")
    return None


LOCAL_REGIONS = [
    "北京", "上海", "天津", "重庆", "河北", "山西", "辽宁", "吉林", "黑龙江",
    "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南",
    "广东", "海南", "四川", "贵州", "云南", "陕西", "甘肃", "青海", "台湾",
    "内蒙古", "广西", "西藏", "宁夏", "新疆", "香港", "澳门", "深圳", "广州",
    "杭州", "南京", "苏州", "成都", "武汉", "西安", "郑州", "长沙", "济南",
    "青岛", "厦门", "宁波", "合肥", "福州", "沈阳", "大连", "东莞", "佛山",
    "珠海", "无锡", "常州", "烟台", "温州", "泉州", "南通", "徐州", "绍兴",
    "嘉兴", "金华", "台州", "中山", "惠州", "潍坊", "唐山", "保定", "廊坊",
    "洛阳", "宜昌", "襄阳", "芜湖", "绵阳", "赣州", "柳州", "桂林", "兰州",
    "乌鲁木齐", "呼和浩特", "银川", "西宁", "海口", "三亚", "贵阳", "昆明",
    "拉萨", "雄安", "浦东", "前海", "海南自贸港",
]
LOCAL_POLICY_ACTION_WORDS = [
    "印发", "发布", "出台", "公布", "实施", "施行", "生效", "推出", "启动",
    "规划", "方案", "办法", "意见", "条例", "规定", "若干措施", "改革", "试点",
]
LOCAL_INDUSTRY_WORDS = [
    "产业", "行业", "跨境电商", "电商", "金融", "科技", "科创", "制造业",
    "人工智能", "算力", "汽车", "半导体", "芯片", "能源", "电力", "医药", "生物",
    "农业", "文旅", "消费", "外贸", "物流", "数据", "数字经济", "服务业", "装备",
    "材料", "低空经济", "机器人", "量子", "区块链", "绿色", "低碳", "贸易", "投资",
    "招商", "信用", "标准", "监管", "审批", "补贴", "港口", "航运", "金融中心",
]
INDUSTRY_STRONG_SIGNAL_WORDS = [
    "行业分类", "行业标准", "国际标准", "国家标准", "行业规则", "行业规范",
    "行业政策", "产业政策", "行业准入", "准入规则", "行业补贴", "产业补贴",
    "行业供需", "供需格局", "行业价格", "价格指数", "行业指数", "行业监管",
    "行业法规", "行业规划", "产能出清", "产能过剩", "行业集中度", "行业自律",
    "执业行为规范", "行业指导意见",
]
INDUSTRY_ACTIVITY_WORDS = [
    "论坛", "展会", "航展", "博览会", "峰会", "大会", "会议", "报告", "白皮书",
    "研究报告", "统计", "数据", "协会", "学会",
]
INDUSTRY_TOPIC_WORDS = ["行业", "产业", "产业链", "制造业", "供需", "产能"]
INDUSTRY_PRICE_WORDS = ["价格", "涨价", "上涨", "下跌", "下滑"]
INDUSTRY_PRICE_HINTS = [
    "价格指数", "租赁价格", "现货报价", "现货价格", "产品价格", "大宗商品价格",
    "均价", "报价", "涨价函", "价格战",
]


def _local_industry_result(title: str, full: str) -> RubricResult | None:
    region = _hit(title, LOCAL_REGIONS)
    if not region:
        return None
    if not _hit(title, LOCAL_POLICY_ACTION_WORDS):
        return None
    if not _hit(title, LOCAL_INDUSTRY_WORDS):
        return None
    return RubricResult(4, "地方行业政策", f"{region} + 地方行业政策/公共服务", "medium")


def _industry_result(title: str, full: str) -> RubricResult | None:
    if (_hit(title, ["大商所", "郑商所", "上期所", "广期所", "中金所",
                     "上海期货交易所", "大连商品交易所", "郑州商品交易所",
                     "中国金融期货交易所", "广州期货交易所"])
            and _hit(title, ["调整", "修订", "修改", "发布", "公告", "优化"])
            and _hit(title, ["交割", "基准", "升贴水", "保证金", "手续费",
                             "涨跌停", "合约", "交易规则", "细则", "限额"])):
        return RubricResult(4, "行业规则", "期货交易所调整合约/交割规则", "medium")
    strong = _hit(title, INDUSTRY_STRONG_SIGNAL_WORDS)
    if strong:
        if _hit(title, ["矛盾", "承压", "依然", "仍然", "值得关注", "观点",
                        "解读", "分析", "年度"]):
            return RubricResult(2, "行业综述", f"行业讨论/综述，非具体规则：{strong}", "medium")
        return RubricResult(4, "行业规则", f"命中行业级规则/标准：{strong}", "medium")
    if _hit(title, INDUSTRY_TOPIC_WORDS):
        if _hit(title, INDUSTRY_ACTIVITY_WORDS):
            return RubricResult(2, "行业例行/活动", "行业会议/论坛/报告等例行活动", "medium")
        if _hit(title, INDUSTRY_PRICE_WORDS):
            return RubricResult(4, "行业价格变化", "行业级供需/价格变化", "medium")
    price_hint = _hit(title, INDUSTRY_PRICE_HINTS)
    if price_hint and _hit(title, ["涨", "跌", "上调", "下调", "提价", "降价", "回暖", "复苏"]):
        return RubricResult(4, "行业价格变化", f"命中行业价格信号：{price_hint}", "medium")
    return None


GENERAL_COMPANY_EVENT_WORDS = [
    "公告", "财报", "业绩", "营收", "净利润", "净利", "亏损", "回购", "分红",
    "派息", "收购", "并购", "合同", "订单", "中标", "投资", "建厂",
    "扩产", "裁员", "召回", "数据泄露", "泄露", "定价", "调价", "涨价", "降价",
    "交付", "上市", "IPO", "退市", "破产", "重组", "拆分", "被罚", "罚款", "起诉",
    "和解", "产能", "投产", "新品", "发布", "推出", "宣布", "融资", "审查调查",
    "接受审查", "被查", "开除党籍", "双开", "立案", "问询", "增资", "减持",
    "增持", "授信", "董事会", "换届", "议案", "出资", "回应",
]
GENERAL_COMPANY_ANCHOR_WORDS = [
    "公司", "集团", "股份", "控股", "交易所", "银行", "基金", "保险",
]


def _title_company_event(title: str) -> bool:
    """标题里有公司主体（或强公司事件词）+ 公司事件 → 3。"""
    if _hit(title, ["协会", "学会", "委员会", "论坛", "峰会", "大会",
                    "展览", "展会", "博览会"]):
        return False
    if (_hit(title, GENERAL_COMPANY_ANCHOR_WORDS)
            and _hit(title, GENERAL_COMPANY_EVENT_WORDS)):
        return True
    if _hit(title, ["营收", "净利润", "净利", "亏损", "财报", "业绩预告",
                    "数据泄露", "议案", "互动平台", "认证", "预告", "IPO"]):
        return True
    return False


def _ticker_company_statement(title: str) -> bool:
    """公司名后直接带股票代码 + 冒号（如 高盛(GS.N)CEO：）→ 公司声明/披露。"""
    head = re.split(r"[：:]", title, maxsplit=1)[0]
    if not TICKER_RE.search(head):
        return False
    if "目标价" in title or "评级" in title:
        return False
    if not _hit(title, GENERAL_COMPANY_EVENT_WORDS):
        return False
    return True


def _company_prefix(title: str) -> str | None:
    """识别“公司名：公告内容”结构；高管表态/观点不算公司公告。"""
    m = COMPANY_PREFIX.match(title)
    if not m:
        # “金十数据12月8日讯，*ST华幸：……”：剥掉来源/时间导语再试一次
        stripped = re.sub(
            r"^(?:金十数据|财联社|格隆汇|证券时报|e公司|新华财经|智通财经|"
            r"界面新闻|第一财经|每日经济新闻)[^，,]{0,40}[，,]\s*",
            "", title,
        )
        if stripped != title:
            m = COMPANY_PREFIX.match(stripped)
    if not m:
        return None
    prefix = m.group(1)
    if prefix in ("金十数据", "金十图示", "金十"):
        return None
    if prefix in NATIONAL_ACTORS or prefix in CHINA_OFFICIAL_NAMES:
        return None
    if _find_china_actor(prefix):
        return None
    if prefix.startswith("据"):
        return None
    if any(k in prefix for k in PREFIX_BLOCK_WORDS):
        return None
    if any(k in prefix for k in ("表示", "认为", "建议")):
        return None
    return prefix


def _is_broker(prefix: str | None) -> bool:
    broker_names = [
        "摩根", "高盛", "花旗", "汇丰", "瑞银", "野村", "巴克莱", "麦格理", "杰富瑞",
        "富瑞", "伯恩斯坦", "考恩", "罗森布拉特", "道明", "德意志", "德银", "美银",
        "美国银行", "瑞士信贷", "法国巴黎银行", "法巴", "ING", "荷兰国际", "渣打",
        "星展", "大和", "中金", "中信", "国泰君安", "海通", "广发", "招商证券",
        "申万", "银河证券", "华泰", "天风", "东吴", "民生证券", "国金", "长江证券",
        "开源证券", "浙商", "方正", "兴业证券", "光大证券", "华宝", "中银", "工银",
        "建银", "农银", "交银", "国信", "平安证券", "中信建投", "中泰", "东方证券",
        "财通", "东兴", "国盛", "国投", "华创", "华安", "华福", "国元", "华西",
        "德邦", "信达", "长城", "财达", "首创", "山西证券", "东北证券", "太平洋",
        "第一创业", "国海", "江海", "东方财富", "同花顺", "凯投", "路透",
    ]
    return bool(prefix) and (
        any(k in prefix for k in ("证券", "研究", "期货", "投行"))
        or any(k in prefix for k in broker_names)
    )


CENTRAL_BANK_TERMS = [
    "美联储", "欧洲央行", "日本央行", "英国央行", "加拿大央行", "澳洲联储",
    "澳洲央行", "瑞士央行", "瑞典央行", "挪威央行", "新西兰联储", "韩国央行",
    "韩国银行", "印度央行", "印度储备银行", "巴西央行", "墨西哥央行",
    "土耳其央行", "波兰央行", "印尼央行", "俄罗斯央行", "德国央行", "法国央行",
    "意大利央行", "西班牙央行", "央行",
]
CB_DECISION_BLOCKERS = [
    "预计", "预测", "概率", "可能", "或将", "有望", "如果", "调查", "经济学家",
    "分析师", "策略师", "押注", "掉期", "期权", "隐含", "静待", "等待", "前瞻",
    "预期将", "预期为", "预期升", "预期降",
]
CB_DECISION_PATTERNS = [
    re.compile(
        r"(?:宣布|决定|将|如期|意外|正式|维持|保持|下调|上调|调降|调升|降低|提高)"
        r"[^。；\n]{0,24}(?:利率|回购|存款|贷款|准备金率|MLF|LPR)"
        r"[^。；\n]{0,24}(?:不变|下调|上调|降至|升至|调至|保持在|维持在|加息|降息|"
        r"收紧|放松|\d+(?:\.\d+)?\s*[%％])"
    ),
    re.compile(r"(?:如期|宣布|决定|意外|正式|将|再次|重启)[^。；\n]{0,4}(?:加息|降息)"),
    re.compile(r"(?:加息|降息)\s*\d+(?:\.\d+)?\s*个?基点"),
    re.compile(r"(?:美联储|央行|联储)[^。；\n]{0,14}(?:加息|降息)\s*(?:至|到)?\s*\d+(?:\.\d+)?\s*[%％]"),
]
FOREIGN_COMPANY_ENTITY_WORDS = [
    "公司", "集团", "企业", "股份", "控股", "交易所", "银行", "基金", "科技",
    "汽车", "电子", "半导体", "制药", "生物", "能源", "航空", "钢铁", "矿业",
    "零售", "软件", "资本", "保险", "平台", "控股", "控股",
]
FOREIGN_COMPANY_EVENT_WORDS = [
    "财报", "业绩", "营收", "净利润", "净利", "亏损", "回购", "分红", "派息",
    "收购", "并购", "合作", "合同", "订单", "中标", "投资", "建厂", "扩产",
    "裁员", "召回", "数据泄露", "泄露", "定价", "涨价", "降价", "交付", "上市",
    "IPO", "退市", "破产", "重组", "拆分", "被罚", "罚款", "起诉", "和解",
    "产能", "投产", "新品", "发布", "推出", "宣布", "股价",
]
TICKER_RE = re.compile(r"[（(](?=[A-Z0-9.]*(?:[0-9]|\.))([A-Z0-9.]{1,12})[）)]")


def _foreign_cb_decision(title: str, content: str) -> bool:
    """外国央行只有正式决议/利率行动才算 4；官员讲话、调查和预测不算。"""
    if _hit(title, CENTRAL_BANK_TERMS):
        evidence = title
    else:
        # 只有标题提示发布会/直播时，才从正文开头找“如期加息/点阵图”等证据；
        # 否则“美联储未来将继续加息”这种正文转述会被误判为正式决议。
        if not _hit(title, ["新闻发布会", "发布会", "直播"]):
            return False
        evidence = content[:160]
        if not _hit(evidence, CENTRAL_BANK_TERMS):
            return False
    # 点阵图/官方预测是央行决议的一部分，即使前面写着“预测”
    if "点阵图" in evidence and _hit(evidence, MAJOR_FOREIGN):
        return True
    if any(word in evidence for word in CB_DECISION_BLOCKERS):
        return False
    if not any(p.search(evidence) for p in CB_DECISION_PATTERNS):
        return False
    return bool(_hit(evidence, MAJOR_FOREIGN) or _hit(title, MAJOR_FOREIGN))


def _foreign_company_event(title: str) -> bool:
    """外国公司的真实经营/公告事件（收购、业绩、定价等）→ 3。"""
    # “美国总统/政府/央行/官员：……”不是公司事件
    if _hit(title, ["总统", "总理", "首相", "部长", "官员", "央行", "政府", "参议院", "众议院"]):
        return False
    entity_positions = [title.find(w) for w in FOREIGN_COMPANY_ENTITY_WORDS if w in title]
    ticker = TICKER_RE.search(title)
    if ticker:
        entity_positions.append(ticker.start())
    if not entity_positions:
        # 极强的公司事件词（不受“电子产品/订单”这类产业词序干扰）
        return bool(_hit(title, ["数据泄露"]))
    first_entity = min(entity_positions)
    if not any(0 <= title.find(w) and title.find(w) > first_entity
               for w in FOREIGN_COMPANY_EVENT_WORDS):
        return False
    return True


def _foreign_decision(title: str, full: str, foreign: str) -> RubricResult:
    """外国消息：普通=1；重大央行/新战争=4；外国公司公告=3。"""
    if _is_yidong_price_flash(full, title):
        return RubricResult(1, "个股异动快讯", "异动快讯仅含业绩/指引", "high")

    content = full[len(title):].strip()
    if _foreign_cb_decision(title, content):
        return RubricResult(4, "外国央行", f"{foreign} 主要央行正式决议/利率行动", "medium")

    # 外国央行购买黄金/外储配置等重大储备动作
    if (_hit(title, CENTRAL_BANK_TERMS)
            and _hit(title, ["购金", "增持黄金", "黄金储备", "储备资产", "增持美债", "减持美债"])
            and _hit(title, MAJOR_FOREIGN)):
        return RubricResult(4, "外国央行", f"{foreign} 央行重大储备配置动作", "medium")

    # 外国对华贸易救济/关税：直接影响中国行业
    if (_hit(title, ["反倾销", "反补贴", "保障措施", "贸易救济", "关税", "出口管制"])
            and _hit(title, ["对华", "中国", "中方", "涉华"])
            and _hit(title, ["终裁", "初裁", "裁定", "决定", "征税", "加征", "复审", "列入", "生效"])):
        return RubricResult(4, "外国贸易规则", f"{foreign} 对华贸易救济/关税动作", "medium")

    # 外国国家级法律/规则（如欧盟《数字市场法》）明确合规期限/实施要求 → 4
    if (re.search(r"《[^》]{1,30}(?:法|条例|法案|规定|规则)[^》]{0,10}》", title)
            and _hit(title, ["合规", "符合", "期限", "过渡期", "生效", "实施", "遵守", "规定"])):
        return RubricResult(4, "外国法规", f"{foreign} 国家/区域级法规要求", "medium")

    # 战事：只依据标题判断；分析/预测/评论/旧闻不升级
    if (_hit(full, ["宣布对", "实施制裁", "宣布制裁", "对其实施制裁"])
            and "制裁" in full):
        return RubricResult(4, "外国地缘", f"{foreign} 宣布制裁，属重大地缘动作", "medium")

    if _hit(title, WAR_WORDS):
        # 大多数冲突新闻是“持续冲突的常规战报/官员表态”→1；只有明确的
        # 新升级/直接打击全球定价/对华才 4，局部小事故 2（旧版按“主要国家”
        # 一刀切 4 会把所有俄乌/中东战报都升成 4，已废弃）。
        high_impact = (
            _hit(title, ["地标", "液化天然气", "原油设施", "石油设施"])
            or _hit(full[:300], ["全球能源", "全球供应", "油价", "阿美",
                                 "石油设施", "原油设施"])
            or ("击落" in title and _hit(title, ["美", "F-16", "F-35", "MQ-9", "战机"]))
            or bool(re.search(
                r"(?:宣布|决定|实施|延长|扩大|新增|升级|启动|达成一致|生效)"
                r"[^。]{0,14}制裁|制裁[^。]{0,14}(?:延长|扩大|新增|升级|生效|实施|启动)",
                title,
            ))
        )
        if high_impact:
            return RubricResult(4, "外国地缘", f"{foreign} + 战争/制裁/直接影响", "medium")
        if _hit(title, ["升级", "扩大", "爆发", "首次", "新一轮", "大规模",
                        "全面战争", "开战", "新阶段", "新战线"]):
            if not _hit(title, ["标志着", "可能", "或将", "预计", "预测", "若", "如果"]):
                return RubricResult(4, "外国地缘", f"{foreign} 冲突新升级", "medium")
        if _hit(title, ["拖累", "展望", "预测", "预计", "分析", "研究", "调查",
                        "解读", "评论", "警告", "风险", "可能", "或将", "未来",
                        "标志着", "披露", "以来", "持续", "仍在", "继续", "影响",
                        "如果", "若", "再次", "感谢", "和平解决", "作出贡献",
                        "呼吁", "祝愿", "威胁", "谴责", "抗议", "希望", "结束",
                        "受伤", "死亡", "人数", "过去", "细节", "通报", "避免",
                        "或许", "考虑", "拒绝", "回应", "表态", "指责", "谴责",
                        "总统", "总理", "首相", "外长", "外交部长", "发言人",
                        "市长", "州长", "国防部", "外交部"]):
            return RubricResult(1, "外国冲突评论", f"{foreign} 冲突相关评论/分析，无新升级", "medium")
        if _hit(title, ["油轮", "海域", "港口", "电站", "发电站", "天然气",
                        "办公楼", "煤矿", "石油", "海里", "船只", "商船", "管道"]):
            if not _hit(full[:240], ["主权", "政府", "官方", "国家", "大规模", "升级"]):
                return RubricResult(2, "外国局部冲突", f"{foreign} 局部/小型冲突，无主权重大表态", "medium")
        return RubricResult(1, "外国普通冲突", f"{foreign} 冲突，但非主要国家/无直接传导", "medium")

    assumption = _hit(title, ASSUMPTION_WORDS)
    if assumption and not _hit(full, ["宣布", "决定", "发布", "决议"]):
        return RubricResult(1, "假设/预测", f"命中假设词 {assumption}", "high")

    if _foreign_company_event(title):
        return RubricResult(3, "外国公司公告", f"{foreign} + 公司经营/公告事件", "medium")

    # 国际大型主权基金/养老金的资产配置变化，按宏观资金流 4
    if (_hit(full, ["主权基金", "养老金", "大型金融机构"])
            and _hit(full, ["减持", "增持", "资产配置", "资金转向", "资金"])):
        return RubricResult(4, "外国大型资金流", f"{foreign} + 大型机构资产配置变化", "medium")

    return RubricResult(1, "外国普通消息", f"{foreign}，无政策/公司/地缘强信号", "medium")


def classify(title: str, content: str = "") -> RubricResult:
    t = (title or "").strip()
    # 用句号隔开标题与正文，避免政策动作/文件词跨“标题+正文”误配成同一句
    full = f"{t}。{(content or '')[:500]}"

    title_actor = _find_china_actor(t)
    actor = _find_china_actor(full)
    policy = _hit(full, POLICY_WORDS)
    prefix = _company_prefix(t)
    foreign = _foreign(t)

    # “加拿大...提振央行...”等：外国语境里的央行不是中国央行
    if (actor == "央行" and foreign
            and not any(x in t for x in ("中国央行", "中国人民银行", "人民银行"))):
        actor = None
    if (title_actor == "央行" and foreign
            and not any(x in t for x in ("中国央行", "中国人民银行", "人民银行"))):
        title_actor = None

    # 部委答记者问 / 发言人回应：属于表态，不是政策发布
    if (_hit(t, ["答记者问", "答记者提问", "回答记者提问", "答问"])
            and not _has_policy_issuance(t, actor or "")):
        return RubricResult(1, "部委答记者问", "部委发言人就有关问题答记者问，未发布政策文件", "medium")

    # 行业协会发布执业规范/自律规则：行业规则 → 4，不按国家政策 5
    if (_hit(t, INDUSTRY_ASSOCIATION_WORDS)
            and _hit(t, ["发布", "印发", "制定", "出台", "修订", "公布", "施行"])
            and _hit(full, ["规范", "标准", "规则", "办法", "指引", "准则", "自律", "执业"])):
        return RubricResult(4, "行业规则", "行业协会发布行业规则/执业规范", "medium")

    # 单个公司被监管立案/处罚：优先级高于“证监会”触发的国家政策
    if prefix and _hit(full, ["证监会", "监管", "立案", "处罚", "警示", "问询", "责令"]):
        return RubricResult(3, "单个公司监管", f"公司 {prefix} 被监管处罚/立案", "high")

    # 1. 国家政策：必须是国家级主体 + 政策文件的发布/修订/征求意见动作
    #    仅出现“政策/监管/会议/利率”等词，或只是工作部署，不再是 5 星。
    if (actor in ("央行", "中国人民银行", "中国央行")
            and _hit(full, ROUTINE_CB) and not _hit(full, RATE_POLICY)):
        return RubricResult(2, "央行日常操作", f"命中 {actor}+{_hit(full, ROUTINE_CB)}，属例行流动性操作", "high")
    if actor and _has_policy_issuance(full, actor):
        return RubricResult(5, "国家政策", f"命中国家级主体 {actor} + 政策发布动作", "high")
    # 中央级会议 headline 直接给出决定（如“中央经济工作会议：提高……”）
    if re.match(r"^(?:中央经济工作会议|中央政治局会议|中央金融工作会议|国务院常务会议)[：:]", t):
        return RubricResult(5, "国家政策", "中央级会议直接公布决定/政策部署", "medium")
    # 部委规范性措辞：“应当/不得/必须/禁止……”
    if actor and _hit(t, ["应当", "不得", "必须", "禁止"]):
        return RubricResult(5, "国家政策", f"国家级主体 {actor} 发布规范性要求", "medium")

    # 中国公司回应外国政策等：公司名前缀优先，不能被“美国商务部”带进外国分支
    if foreign and prefix and not _is_broker(prefix) and not _foreign(prefix):
        return RubricResult(3, "单个公司公告", f"公司名前缀 {prefix}（回应外国事项）", "medium")

    # 外国消息：标题没有中国主体（中国官员/中国/中方等）时才走外国分支
    china_subject = bool(
        title_actor
        or _hit(t, CHINA_OFFICIAL_NAMES)
        or _hit(t, ["中国", "中方", "我国", "全国", "国内"])
        or _hit(t, ["中美", "中俄", "中欧", "中日", "中韩", "中法", "中德",
                    "中英", "中印", "中越", "中菲", "中澳", "中阿"])
    )
    if foreign and not china_subject:
        return _foreign_decision(t, full, foreign)

    # 公司被监管处罚/立案：优先按单个公司公告，不按“证监会国家政策”
    if prefix and _hit(full, ["证监会", "监管", "立案", "处罚", "警示", "问询", "责令"]):
        return RubricResult(3, "单个公司监管", f"公司 {prefix} 被监管处罚/立案", "high")

    # 方案 C：异动 + 业绩/指引，优先于汇总/公司规则
    if _is_yidong_price_flash(full, t):
        return RubricResult(
            1, "个股异动快讯",
            "异动快讯仅含业绩/指引，无监管/事故类事件",
            "high",
        )

    low_value = _low_value_result(t, full, prefix)
    if low_value:
        return low_value
    if _is_plain_price_quote(t, full):
        return RubricResult(1, "个股涨跌幅快讯", "只有价格涨跌/行情描述，无公司或政策事件", "high")

    local_industry = _local_industry_result(t, full)
    if local_industry:
        return local_industry

    if _ticker_company_statement(t) or _title_company_event(t):
        return RubricResult(3, "单个公司公告", "标题含公司主体/股票代码及经营事件", "medium")

    # 3. 假设/预测
    assumption = _hit(t, ASSUMPTION_WORDS)
    # “同比 0.5%，预期 0.7%，前值 0.40%”是已公布数据的预期值列，不是预测
    data_release = bool(
        assumption == "预期"
        and _hit(t, ["同比", "环比", "前值"])
        and re.search(r"\d", t)
    )
    if assumption and not data_release:
        company_bypass = bool(
            prefix and not _is_broker(prefix)
            and (TICKER_RE.search(t) or _is_company(full))
        )
        if not company_bypass:
            return RubricResult(1, "假设/预测", f"命中假设词 {assumption}", "high")

    # 4. 汇总：含更高类型则升，否则 1
    summary = _is_summary(t)
    if summary:
        summary_event = _hit(full, SUMMARY_EVENT_WORDS)
        if summary_event:
            if _is_company(full):
                return RubricResult(
                    3, "汇总含公司公告",
                    f"汇总词 {summary} + 公司事件 {summary_event}",
                    "medium",
                )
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

    company = _is_company(t)
    if not company and re.fullmatch(r"金十数据\d{1,2}月\d{1,2}日讯", t):
        # 标题被截得只剩“金十数据12月9日讯”时，只能退回到正文找公司信号
        company = _is_company(full)
    if company:
        if _hit(full, INDUSTRY_IMPACT):
            return RubricResult(4, "公司事件影响行业", f"命中公司公告 {company} + 行业影响词", "low")
        return RubricResult(3, "单个公司公告", f"命中公司公告词 {company}", "high")

    # 6. 行业级规则/标准/价格（旧版“全文出现行业/产业/价格→4”已废弃）
    industry_result = _industry_result(t, full)
    if industry_result:
        return industry_result

    # 7. 纯行情
    market = _hit(t, PURE_MARKET)
    if market and not _is_company(full) and industry_result is None:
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
