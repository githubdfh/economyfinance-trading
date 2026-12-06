"""
规则化利好公司分析器

不依赖 LLM，基于关键词匹配 + 行业/概念→龙头公司映射，
快速判断每条资讯利好哪些 A 股主板上市公司。

分析逻辑：
1. 先从资讯中提取股票代码（已有 related_stocks）
2. 匹配行业/概念关键词，映射到对应板块龙头公司
3. 按匹配度评分，取 TOP 5
"""
import re
from typing import List, Dict

from loguru import logger


# ============================================================
# 行业/概念 → 主板龙头公司映射表
# 每家公司: {code, name, weight} — weight 表示作为龙头的权重(1-5)
# ============================================================

SECTOR_STOCKS: Dict[str, List[Dict]] = {
    # === AI / 算力 ===
    "AI": [
        {"code": "600588", "name": "用友网络", "weight": 4},
        {"code": "600570", "name": "恒生电子", "weight": 4},
        {"code": "600797", "name": "浙大网新", "weight": 3},
        {"code": "600845", "name": "宝信软件", "weight": 4},
        {"code": "600718", "name": "东软集团", "weight": 3},
        {"code": "600536", "name": "中国软件", "weight": 4},
        {"code": "000977", "name": "浪潮信息", "weight": 5},
        {"code": "000066", "name": "中国长城", "weight": 4},
        {"code": "603019", "name": "中科曙光", "weight": 5},  # 主板？603 是沪市主板
    ],
    "算力": [
        {"code": "000977", "name": "浪潮信息", "weight": 5},
        {"code": "603019", "name": "中科曙光", "weight": 5},
        {"code": "600845", "name": "宝信软件", "weight": 4},
        {"code": "600797", "name": "浙大网新", "weight": 3},
    ],
    "GPU": [
        {"code": "603019", "name": "中科曙光", "weight": 4},
        {"code": "000977", "name": "浪潮信息", "weight": 4},
        {"code": "600845", "name": "宝信软件", "weight": 3},
    ],
    "ChatGPT": [
        {"code": "600588", "name": "用友网络", "weight": 3},
        {"code": "600570", "name": "恒生电子", "weight": 3},
        {"code": "000977", "name": "浪潮信息", "weight": 4},
        {"code": "603019", "name": "中科曙光", "weight": 4},
    ],
    "大模型": [
        {"code": "600588", "name": "用友网络", "weight": 4},
        {"code": "600536", "name": "中国软件", "weight": 4},
        {"code": "000066", "name": "中国长城", "weight": 3},
        {"code": "600797", "name": "浙大网新", "weight": 3},
    ],

    # === 半导体 / 芯片 ===
    "半导体": [
        {"code": "600584", "name": "长电科技", "weight": 5},
        {"code": "600171", "name": "上海贝岭", "weight": 4},
        {"code": "600460", "name": "士兰微", "weight": 5},
        {"code": "002049", "name": "紫光国微", "weight": 5},
        {"code": "002371", "name": "北方华创", "weight": 5},
        {"code": "002156", "name": "通富微电", "weight": 4},
    ],
    "芯片": [
        {"code": "600584", "name": "长电科技", "weight": 5},
        {"code": "600460", "name": "士兰微", "weight": 5},
        {"code": "002371", "name": "北方华创", "weight": 5},
        {"code": "002049", "name": "紫光国微", "weight": 5},
        {"code": "600171", "name": "上海贝岭", "weight": 4},
    ],
    "集成电路": [
        {"code": "600584", "name": "长电科技", "weight": 5},
        {"code": "002371", "name": "北方华创", "weight": 5},
        {"code": "600460", "name": "士兰微", "weight": 4},
        {"code": "002156", "name": "通富微电", "weight": 4},
    ],

    # === 新能源 / 光伏 / 锂电 ===
    "光伏": [
        {"code": "601012", "name": "隆基绿能", "weight": 5},
        {"code": "600438", "name": "通威股份", "weight": 5},
        {"code": "002129", "name": "TCL中环", "weight": 5},
        {"code": "601865", "name": "福莱特", "weight": 4},
        {"code": "002459", "name": "晶澳科技", "weight": 4},
    ],
    "新能源": [
        {"code": "601012", "name": "隆基绿能", "weight": 4},
        {"code": "600438", "name": "通威股份", "weight": 4},
        {"code": "002594", "name": "比亚迪", "weight": 5},
        {"code": "600030", "name": "中信证券", "weight": 2},  # 不太相关，占位
    ],
    "锂电池": [
        {"code": "002594", "name": "比亚迪", "weight": 5},
        {"code": "002460", "name": "赣锋锂业", "weight": 5},
        {"code": "002466", "name": "天齐锂业", "weight": 5},
        {"code": "600884", "name": "杉杉股份", "weight": 4},
        {"code": "002709", "name": "天赐材料", "weight": 4},
    ],
    "锂电": [
        {"code": "002594", "name": "比亚迪", "weight": 5},
        {"code": "002460", "name": "赣锋锂业", "weight": 5},
        {"code": "002466", "name": "天齐锂业", "weight": 5},
        {"code": "600884", "name": "杉杉股份", "weight": 4},
    ],
    "新能源车": [
        {"code": "002594", "name": "比亚迪", "weight": 5},
        {"code": "600104", "name": "上汽集团", "weight": 4},
        {"code": "601238", "name": "广汽集团", "weight": 4},
        {"code": "000625", "name": "长安汽车", "weight": 4},
        {"code": "600006", "name": "东风汽车", "weight": 3},
    ],
    "储能": [
        {"code": "600438", "name": "通威股份", "weight": 4},
        {"code": "601012", "name": "隆基绿能", "weight": 3},
        {"code": "002460", "name": "赣锋锂业", "weight": 4},
        {"code": "002709", "name": "天赐材料", "weight": 3},
    ],

    # === 金融 / 银行 / 券商 ===
    "银行": [
        {"code": "600036", "name": "招商银行", "weight": 5},
        {"code": "601398", "name": "工商银行", "weight": 5},
        {"code": "601288", "name": "农业银行", "weight": 5},
        {"code": "601939", "name": "建设银行", "weight": 5},
        {"code": "600000", "name": "浦发银行", "weight": 4},
        {"code": "000001", "name": "平安银行", "weight": 4},
        {"code": "601166", "name": "兴业银行", "weight": 4},
    ],
    "降准": [
        {"code": "600036", "name": "招商银行", "weight": 5},
        {"code": "601318", "name": "中国平安", "weight": 4},
        {"code": "601166", "name": "兴业银行", "weight": 4},
        {"code": "000001", "name": "平安银行", "weight": 4},
        {"code": "600030", "name": "中信证券", "weight": 3},
    ],
    "降息": [
        {"code": "600036", "name": "招商银行", "weight": 4},
        {"code": "601318", "name": "中国平安", "weight": 4},
        {"code": "600030", "name": "中信证券", "weight": 4},
        {"code": "601166", "name": "兴业银行", "weight": 3},
    ],
    "券商": [
        {"code": "600030", "name": "中信证券", "weight": 5},
        {"code": "601211", "name": "国泰君安", "weight": 4},
        {"code": "600036", "name": "招商银行", "weight": 2},
        {"code": "000166", "name": "申万宏源", "weight": 4},
        {"code": "601688", "name": "华泰证券", "weight": 4},
    ],
    "保险": [
        {"code": "601318", "name": "中国平安", "weight": 5},
        {"code": "601628", "name": "中国人寿", "weight": 4},
        {"code": "601336", "name": "新华保险", "weight": 4},
    ],
    "地产": [
        {"code": "600048", "name": "保利发展", "weight": 5},
        {"code": "000002", "name": "万科A", "weight": 5},
        {"code": "600383", "name": "金地集团", "weight": 4},
    ],

    # === 消费 ===
    "白酒": [
        {"code": "600519", "name": "贵州茅台", "weight": 5},
        {"code": "000858", "name": "五粮液", "weight": 5},
        {"code": "000568", "name": "泸州老窖", "weight": 4},
        {"code": "600809", "name": "山西汾酒", "weight": 4},
    ],
    "消费": [
        {"code": "600519", "name": "贵州茅台", "weight": 4},
        {"code": "000858", "name": "五粮液", "weight": 4},
        {"code": "600887", "name": "伊利股份", "weight": 4},
        {"code": "000333", "name": "美的集团", "weight": 4},
        {"code": "000651", "name": "格力电器", "weight": 3},
    ],
    "食品饮料": [
        {"code": "600519", "name": "贵州茅台", "weight": 5},
        {"code": "000858", "name": "五粮液", "weight": 5},
        {"code": "600887", "name": "伊利股份", "weight": 4},
        {"code": "603288", "name": "海天味业", "weight": 4},
    ],
    "医药": [
        {"code": "600276", "name": "恒瑞医药", "weight": 5},
        {"code": "601318", "name": "中国平安", "weight": 2},
        {"code": "000538", "name": "云南白药", "weight": 4},
        {"code": "600196", "name": "复星医药", "weight": 4},
        {"code": "000423", "name": "东阿阿胶", "weight": 3},
    ],
    "创新药": [
        {"code": "600276", "name": "恒瑞医药", "weight": 5},
        {"code": "600196", "name": "复星医药", "weight": 4},
        {"code": "000538", "name": "云南白药", "weight": 3},
    ],

    # === 科技 / 数字 ===
    "数字经济": [
        {"code": "600588", "name": "用友网络", "weight": 4},
        {"code": "600536", "name": "中国软件", "weight": 4},
        {"code": "600845", "name": "宝信软件", "weight": 4},
        {"code": "000977", "name": "浪潮信息", "weight": 4},
    ],
    "信创": [
        {"code": "600536", "name": "中国软件", "weight": 5},
        {"code": "000066", "name": "中国长城", "weight": 4},
        {"code": "600718", "name": "东软集团", "weight": 3},
    ],
    "数据要素": [
        {"code": "600588", "name": "用友网络", "weight": 3},
        {"code": "600536", "name": "中国软件", "weight": 3},
        {"code": "600845", "name": "宝信软件", "weight": 3},
    ],
    "机器人": [
        {"code": "002747", "name": "埃斯顿", "weight": 4},
        {"code": "002232", "name": "启明信息", "weight": 3},
        {"code": "600588", "name": "用友网络", "weight": 2},
    ],

    # === 基建 / 周期 ===
    "基建": [
        {"code": "601668", "name": "中国建筑", "weight": 5},
        {"code": "601390", "name": "中国中铁", "weight": 4},
        {"code": "601186", "name": "中国铁建", "weight": 4},
        {"code": "600028", "name": "中国石化", "weight": 3},
    ],
    "一带一路": [
        {"code": "601668", "name": "中国建筑", "weight": 4},
        {"code": "601390", "name": "中国中铁", "weight": 4},
        {"code": "601898", "name": "中煤能源", "weight": 3},
    ],
    "钢铁": [
        {"code": "600019", "name": "宝钢股份", "weight": 5},
        {"code": "000898", "name": "鞍钢股份", "weight": 4},
        {"code": "600005", "name": "武钢股份", "weight": 3},
    ],
    "煤炭": [
        {"code": "601088", "name": "中国神华", "weight": 5},
        {"code": "601898", "name": "中煤能源", "weight": 4},
        {"code": "600188", "name": "兖州煤业", "weight": 4},
    ],
    "石油": [
        {"code": "601857", "name": "中国石油", "weight": 5},
        {"code": "600028", "name": "中国石化", "weight": 5},
        {"code": "600688", "name": "上海石化", "weight": 3},
    ],
    "有色": [
        {"code": "601899", "name": "紫金矿业", "weight": 5},
        {"code": "600362", "name": "江西铜业", "weight": 4},
        {"code": "000878", "name": "云南铜业", "weight": 3},
    ],

    # === 国防军工 ===
    "军工": [
        {"code": "600893", "name": "航发动力", "weight": 5},
        {"code": "000768", "name": "中航西飞", "weight": 4},
        {"code": "600760", "name": "中航沈飞", "weight": 5},
        {"code": "600118", "name": "中国卫星", "weight": 4},
    ],
    "国防": [
        {"code": "600760", "name": "中航沈飞", "weight": 5},
        {"code": "600893", "name": "航发动力", "weight": 5},
        {"code": "000768", "name": "中航西飞", "weight": 4},
    ],

    # === 其他热点 ===
    "房地产": [
        {"code": "600048", "name": "保利发展", "weight": 5},
        {"code": "000002", "name": "万科A", "weight": 5},
        {"code": "600383", "name": "金地集团", "weight": 4},
    ],
    "家电": [
        {"code": "000333", "name": "美的集团", "weight": 5},
        {"code": "000651", "name": "格力电器", "weight": 4},
        {"code": "002508", "name": "老板电器", "weight": 3},
    ],
    "汽车": [
        {"code": "002594", "name": "比亚迪", "weight": 5},
        {"code": "600104", "name": "上汽集团", "weight": 4},
        {"code": "000625", "name": "长安汽车", "weight": 4},
        {"code": "601238", "name": "广汽集团", "weight": 4},
    ],
    "农业": [
        {"code": "600598", "name": "北大荒", "weight": 4},
        {"code": "000895", "name": "双汇发展", "weight": 4},
        {"code": "600371", "name": "万向德农", "weight": 3},
    ],
    "黄金": [
        {"code": "601899", "name": "紫金矿业", "weight": 5},
        {"code": "600547", "name": "山东黄金", "weight": 5},
        {"code": "600489", "name": "中金黄金", "weight": 4},
    ],
    "5G": [
        {"code": "600050", "name": "中国联通", "weight": 5},
        {"code": "600028", "name": "中国石化", "weight": 1},
        {"code": "000063", "name": "中兴通讯", "weight": 5},
        {"code": "600498", "name": "烽火通信", "weight": 4},
    ],
    "华为": [
        {"code": "000063", "name": "中兴通讯", "weight": 4},
        {"code": "600498", "name": "烽火通信", "weight": 3},
        {"code": "600745", "name": "闻泰科技", "weight": 4},
    ],
    "苹果": [
        {"code": "002475", "name": "立讯精密", "weight": 5},
        {"code": "601138", "name": "工业富联", "weight": 4},
        {"code": "002241", "name": "歌尔股份", "weight": 4},
    ],
    "特斯拉": [
        {"code": "002594", "name": "比亚迪", "weight": 4},
        {"code": "601689", "name": "拓普集团", "weight": 4},
        {"code": "002475", "name": "立讯精密", "weight": 3},
    ],

    # === 宏观关键词（利好大盘蓝筹） ===
    "证监会": [
        {"code": "600030", "name": "中信证券", "weight": 4},
        {"code": "601211", "name": "国泰君安", "weight": 3},
    ],
    "央行": [
        {"code": "600036", "name": "招商银行", "weight": 4},
        {"code": "601318", "name": "中国平安", "weight": 3},
    ],
    "国务院": [
        {"code": "600036", "name": "招商银行", "weight": 3},
        {"code": "600030", "name": "中信证券", "weight": 3},
    ],
    "政治局": [
        {"code": "600036", "name": "招商银行", "weight": 3},
        {"code": "600030", "name": "中信证券", "weight": 3},
    ],
}


# 个股名称 → 代码 的反向映射（用于从资讯中提取公司名）
_COMPANY_NAME_TO_CODE = {}
for sector, stocks in SECTOR_STOCKS.items():
    for s in stocks:
        code = s["code"]
        name = s["name"]
        if code not in _COMPANY_NAME_TO_CODE:
            _COMPANY_NAME_TO_CODE[code] = name


def _get_stock_name_by_code(code: str) -> str:
    """根据股票代码查公司简称"""
    return _COMPANY_NAME_TO_CODE.get(code, code)


class RulesBenefitAnalyzer:
    """
    基于规则的利好公司分析器

    分析逻辑：
    1. 从资讯标题和内容中匹配行业/概念关键词
    2. 每个匹配到的关键词对应一组龙头公司，按权重打分
    3. 同一家公司被多个关键词命中则分数叠加
    4. 资讯中直接提到的公司名加高分
    5. 按总分排序取 TOP 5
    """

    def __init__(self, max_results: int = 5):
        self.max_results = max_results

    def analyze(self, title: str, content: str, related_stocks: List[str] = None) -> List[dict]:
        """
        分析一条资讯利好哪些公司。

        返回:
            [{code, name, reason, score}] — 按利好程度从高到低，最多 max_results 条
        """
        text = (title or "") + " " + (content or "")
        if not text.strip():
            return []

        scores: Dict[str, dict] = {}  # code -> {name, total_score, reasons}

        # 1. 匹配行业/概念关键词
        for keyword, stocks in SECTOR_STOCKS.items():
            if keyword in text:
                for s in stocks:
                    code = s["code"]
                    weight = s["weight"]
                    if code not in scores:
                        scores[code] = {
                            "name": s["name"],
                            "total_score": 0,
                            "reasons": [],
                        }
                    scores[code]["total_score"] += weight
                    if keyword not in scores[code]["reasons"]:
                        scores[code]["reasons"].append(keyword)

        # 2. 已有 related_stocks 中的股票加分
        if related_stocks:
            for code in related_stocks:
                # 只处理主板的
                from utils.stock_board import get_stock_board
                if get_stock_board(code) != "main":
                    continue
                if code not in scores:
                    name = _get_stock_name_by_code(code)
                    scores[code] = {
                        "name": name if name != code else code,
                        "total_score": 0,
                        "reasons": [],
                    }
                scores[code]["total_score"] += 3
                scores[code]["reasons"].append("直接关联")

        # 3. 转换为列表并排序
        result = []
        for code, info in scores.items():
            total = info["total_score"]
            if total <= 0:
                continue

            # 归一化到 1-5 分
            score = min(5, max(1, int(total / 2)))
            reasons = info["reasons"][:3]  # 最多3个理由
            reason_str = "、".join(reasons) + "利好" if reasons else "相关行业利好"

            result.append({
                "code": code,
                "name": info["name"],
                "reason": reason_str,
                "score": score,
            })

        # 按分数倒序
        result.sort(key=lambda x: (-x["score"], -len(x["reason"])))

        return result[: self.max_results]


def analyze_benefit(title: str, content: str, related_stocks: List[str] = None) -> List[dict]:
    """便捷函数：单条资讯分析"""
    analyzer = RulesBenefitAnalyzer()
    return analyzer.analyze(title, content, related_stocks)
