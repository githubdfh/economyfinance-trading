"""
A 股主板股票信息表（代码 → 名称 + 总市值）

总市值为近似值（单位：亿元，约 2026 年中量级），
用于大/中/小市值的粗略分类过滤，不要求精确。
"""
import re


# 代码 -> {name, market_cap}  market_cap 单位：亿元
STOCK_INFO = {
    # ===== 银行 =====
    "600036": {"name": "招商银行", "market_cap": 9000},
    "601398": {"name": "工商银行", "market_cap": 18000},
    "601288": {"name": "农业银行", "market_cap": 13000},
    "601939": {"name": "建设银行", "market_cap": 16000},
    "601988": {"name": "中国银行", "market_cap": 11000},
    "601328": {"name": "交通银行", "market_cap": 5000},
    "600000": {"name": "浦发银行", "market_cap": 2500},
    "000001": {"name": "平安银行", "market_cap": 2200},
    "601166": {"name": "兴业银行", "market_cap": 4000},
    "600015": {"name": "华夏银行", "market_cap": 1000},
    "601818": {"name": "光大银行", "market_cap": 1800},
    "600016": {"name": "民生银行", "market_cap": 1500},
    "601169": {"name": "北京银行", "market_cap": 1200},
    "601009": {"name": "南京银行", "market_cap": 800},
    "600919": {"name": "江苏银行", "market_cap": 1500},
    "601229": {"name": "上海银行", "market_cap": 1100},
    "601998": {"name": "中信银行", "market_cap": 2500},

    # ===== 保险 =====
    "601318": {"name": "中国平安", "market_cap": 12000},
    "601628": {"name": "中国人寿", "market_cap": 10000},
    "601336": {"name": "新华保险", "market_cap": 1200},
    "601601": {"name": "中国太保", "market_cap": 2500},
    "601319": {"name": "中国人保", "market_cap": 3000},

    # ===== 券商 =====
    "600030": {"name": "中信证券", "market_cap": 3500},
    "601211": {"name": "国泰君安", "market_cap": 2000},
    "601688": {"name": "华泰证券", "market_cap": 1500},
    "000166": {"name": "申万宏源", "market_cap": 1200},
    "600109": {"name": "国金证券", "market_cap": 400},
    "000776": {"name": "广发证券", "market_cap": 1000},
    "600999": {"name": "招商证券", "market_cap": 1200},
    "601788": {"name": "光大证券", "market_cap": 800},
    "601377": {"name": "兴业证券", "market_cap": 600},

    # ===== 地产 =====
    "600048": {"name": "保利发展", "market_cap": 1500},
    "000002": {"name": "万科A", "market_cap": 1800},
    "600383": {"name": "金地集团", "market_cap": 500},
    "600340": {"name": "华夏幸福", "market_cap": 150},
    "001979": {"name": "招商蛇口", "market_cap": 1200},
    "600606": {"name": "绿地控股", "market_cap": 500},

    # ===== 白酒/食品饮料 =====
    "600519": {"name": "贵州茅台", "market_cap": 22000},
    "000858": {"name": "五粮液", "market_cap": 7000},
    "000568": {"name": "泸州老窖", "market_cap": 2500},
    "600809": {"name": "山西汾酒", "market_cap": 2000},
    "000596": {"name": "古井贡酒", "market_cap": 800},
    "600779": {"name": "水井坊", "market_cap": 300},
    "600887": {"name": "伊利股份", "market_cap": 2000},
    "603288": {"name": "海天味业", "market_cap": 3000},
    "000895": {"name": "双汇发展", "market_cap": 800},
    "600298": {"name": "安琪酵母", "market_cap": 300},
    "600597": {"name": "光明乳业", "market_cap": 200},
    "600559": {"name": "老白干酒", "market_cap": 150},
    "600702": {"name": "舍得酒业", "market_cap": 400},

    # ===== 家电 =====
    "000333": {"name": "美的集团", "market_cap": 5000},
    "000651": {"name": "格力电器", "market_cap": 2000},
    "002508": {"name": "老板电器", "market_cap": 200},
    "000921": {"name": "海信家电", "market_cap": 400},
    "600690": {"name": "海尔智家", "market_cap": 2500},
    "002032": {"name": "苏泊尔", "market_cap": 400},
    "002035": {"name": "华帝股份", "market_cap": 100},

    # ===== 医药 =====
    "600276": {"name": "恒瑞医药", "market_cap": 3000},
    "000538": {"name": "云南白药", "market_cap": 1000},
    "600196": {"name": "复星医药", "market_cap": 800},
    "000423": {"name": "东阿阿胶", "market_cap": 400},
    "600085": {"name": "同仁堂", "market_cap": 600},
    "600436": {"name": "片仔癀", "market_cap": 1500},
    "600535": {"name": "天士力", "market_cap": 200},
    "002007": {"name": "华兰生物", "market_cap": 250},
    "600062": {"name": "华润双鹤", "market_cap": 200},
    "600267": {"name": "海正药业", "market_cap": 150},
    "600572": {"name": "康恩贝", "market_cap": 100},

    # ===== 汽车 =====
    "002594": {"name": "比亚迪", "market_cap": 10000},
    "600104": {"name": "上汽集团", "market_cap": 2000},
    "601238": {"name": "广汽集团", "market_cap": 1200},
    "000625": {"name": "长安汽车", "market_cap": 1200},
    "600006": {"name": "东风汽车", "market_cap": 200},
    "600166": {"name": "福田汽车", "market_cap": 150},
    "000550": {"name": "江铃汽车", "market_cap": 150},
    "601689": {"name": "拓普集团", "market_cap": 600},
    "000581": {"name": "威孚高科", "market_cap": 300},

    # ===== 新能源/光伏/锂电 =====
    "601012": {"name": "隆基绿能", "market_cap": 2500},
    "600438": {"name": "通威股份", "market_cap": 1500},
    "002129": {"name": "TCL中环", "market_cap": 1000},
    "601865": {"name": "福莱特", "market_cap": 600},
    "002459": {"name": "晶澳科技", "market_cap": 500},
    "002460": {"name": "赣锋锂业", "market_cap": 800},
    "002466": {"name": "天齐锂业", "market_cap": 600},
    "600884": {"name": "杉杉股份", "market_cap": 300},
    "002709": {"name": "天赐材料", "market_cap": 400},
    "002812": {"name": "恩捷股份", "market_cap": 500},
    "603799": {"name": "华友钴业", "market_cap": 600},
    "002074": {"name": "国轩高科", "market_cap": 400},

    # ===== 半导体/芯片 =====
    "600584": {"name": "长电科技", "market_cap": 600},
    "600171": {"name": "上海贝岭", "market_cap": 200},
    "600460": {"name": "士兰微", "market_cap": 500},
    "002049": {"name": "紫光国微", "market_cap": 800},
    "002371": {"name": "北方华创", "market_cap": 1500},
    "002156": {"name": "通富微电", "market_cap": 300},
    "600745": {"name": "闻泰科技", "market_cap": 500},
    "603501": {"name": "韦尔股份", "market_cap": 1000},
    "600667": {"name": "太极实业", "market_cap": 200},

    # ===== AI/软件/算力 =====
    "600588": {"name": "用友网络", "market_cap": 600},
    "600570": {"name": "恒生电子", "market_cap": 500},
    "600797": {"name": "浙大网新", "market_cap": 100},
    "600845": {"name": "宝信软件", "market_cap": 600},
    "600718": {"name": "东软集团", "market_cap": 200},
    "600536": {"name": "中国软件", "market_cap": 300},
    "000977": {"name": "浪潮信息", "market_cap": 700},
    "000066": {"name": "中国长城", "market_cap": 400},
    "603019": {"name": "中科曙光", "market_cap": 600},
    "002230": {"name": "科大讯飞", "market_cap": 1200},

    # ===== 5G/通信 =====
    "600050": {"name": "中国联通", "market_cap": 1500},
    "000063": {"name": "中兴通讯", "market_cap": 1200},
    "600498": {"name": "烽火通信", "market_cap": 200},
    "600522": {"name": "中天科技", "market_cap": 400},
    "002281": {"name": "光迅科技", "market_cap": 200},
    "600487": {"name": "亨通光电", "market_cap": 300},

    # ===== 消费电子 =====
    "002475": {"name": "立讯精密", "market_cap": 2500},
    "601138": {"name": "工业富联", "market_cap": 5000},
    "002241": {"name": "歌尔股份", "market_cap": 500},
    "000725": {"name": "京东方A", "market_cap": 1500},
    "000050": {"name": "深天马A", "market_cap": 200},
    "002456": {"name": "欧菲光", "market_cap": 200},
    "002106": {"name": "莱宝高科", "market_cap": 80},

    # ===== 军工 =====
    "600893": {"name": "航发动力", "market_cap": 1200},
    "000768": {"name": "中航西飞", "market_cap": 800},
    "600760": {"name": "中航沈飞", "market_cap": 1500},
    "600118": {"name": "中国卫星", "market_cap": 400},
    "600038": {"name": "中直股份", "market_cap": 200},
    "002025": {"name": "航天电器", "market_cap": 300},
    "600855": {"name": "航天长峰", "market_cap": 80},

    # ===== 基建/建筑 =====
    "601668": {"name": "中国建筑", "market_cap": 2500},
    "601390": {"name": "中国中铁", "market_cap": 1500},
    "601186": {"name": "中国铁建", "market_cap": 1000},
    "601669": {"name": "中国电建", "market_cap": 800},
    "601800": {"name": "中国交建", "market_cap": 1000},
    "601618": {"name": "中国中冶", "market_cap": 600},

    # ===== 钢铁/煤炭/有色 =====
    "600019": {"name": "宝钢股份", "market_cap": 1500},
    "000898": {"name": "鞍钢股份", "market_cap": 400},
    "000708": {"name": "中信特钢", "market_cap": 500},
    "601088": {"name": "中国神华", "market_cap": 7000},
    "601898": {"name": "中煤能源", "market_cap": 1200},
    "600188": {"name": "兖州煤业", "market_cap": 800},
    "601899": {"name": "紫金矿业", "market_cap": 4000},
    "600362": {"name": "江西铜业", "market_cap": 600},
    "000878": {"name": "云南铜业", "market_cap": 200},
    "600547": {"name": "山东黄金", "market_cap": 800},
    "600489": {"name": "中金黄金", "market_cap": 400},
    "601857": {"name": "中国石油", "market_cap": 12000},
    "600028": {"name": "中国石化", "market_cap": 6000},
    "600688": {"name": "上海石化", "market_cap": 300},
    "000630": {"name": "铜陵有色", "market_cap": 200},
    "601212": {"name": "白银有色", "market_cap": 300},

    # ===== 电力/公用事业 =====
    "600900": {"name": "长江电力", "market_cap": 5000},
    "600795": {"name": "国电电力", "market_cap": 1200},
    "600011": {"name": "华能国际", "market_cap": 800},
    "600023": {"name": "浙能电力", "market_cap": 500},
    "000027": {"name": "深圳能源", "market_cap": 200},
    "600886": {"name": "国投电力", "market_cap": 700},
    "000883": {"name": "湖北能源", "market_cap": 300},

    # ===== 农业/种业 =====
    "600598": {"name": "北大荒", "market_cap": 300},
    "600313": {"name": "农发种业", "market_cap": 80},
    "000998": {"name": "隆平高科", "market_cap": 150},
    "000713": {"name": "丰乐种业", "market_cap": 50},
    "002041": {"name": "登海种业", "market_cap": 80},
    "600371": {"name": "万向德农", "market_cap": 40},

    # ===== 交运/物流 =====
    "600018": {"name": "上港集团", "market_cap": 1200},
    "601919": {"name": "中远海控", "market_cap": 1500},
    "600009": {"name": "上海机场", "market_cap": 1000},
    "600115": {"name": "东方航空", "market_cap": 600},
    "601111": {"name": "中国国航", "market_cap": 1000},
    "002352": {"name": "顺丰控股", "market_cap": 1800},

    # ===== 零售/百货 =====
    "600859": {"name": "王府井", "market_cap": 200},
    "000882": {"name": "华联股份", "market_cap": 80},
    "600827": {"name": "百联股份", "market_cap": 150},
    "600361": {"name": "华联综超", "market_cap": 50},
}


def get_stock_name(code: str) -> str:
    """
    根据股票代码获取公司简称。
    查不到映射时返回原代码。
    """
    if not code:
        return ""

    clean_code = code.strip().upper()
    digits = re.sub(r'[^0-9]', '', clean_code)

    if clean_code in STOCK_INFO:
        return STOCK_INFO[clean_code]["name"]
    if digits in STOCK_INFO:
        return STOCK_INFO[digits]["name"]
    return code


def get_market_cap(code: str) -> float:
    """
    根据股票代码获取总市值（单位：亿元）。
    查不到返回 None。
    """
    if not code:
        return None

    clean_code = code.strip().upper()
    digits = re.sub(r'[^0-9]', '', clean_code)

    if clean_code in STOCK_INFO:
        return STOCK_INFO[clean_code].get("market_cap")
    if digits in STOCK_INFO:
        return STOCK_INFO[digits].get("market_cap")
    return None


def is_large_cap(code: str, threshold: float = 1000) -> bool:
    """
    判断是否为大市值公司（默认 > 1000 亿算大市值）。
    查不到市值数据时默认不算大市值（偏向于保留）。
    """
    cap = get_market_cap(code)
    if cap is None:
        return False
    return cap > threshold
