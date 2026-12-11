#!/usr/bin/env python3
"""
事件名称中文化。

苹果日历/Google 日历显示的是 ICS 的 SUMMARY 字段，上游源站给的是英文，
这里做一层映射，输出「地区 + 中文指标名」的形式，例如：
    USD Nonfarm Payrolls  ->  美国 非农就业人数

注意：
  - ICS 里逗号需转义为 \\, （如 "ex Food\\, Energy"），查表前先还原。
  - 翻译放在「生成后、写出前」执行，不影响基于英文名的去重逻辑。
"""

# 地区前缀
# 注意：上游 ICS 用货币代码做前缀，日本是 JPY 不是 JPN（JPN 是抓取文件名）
PREFIX = {
    "USD": "美国",
    "EUR": "欧元区",
    "CNY": "中国",
    "JPY": "日本",
    "JPN": "日本",
    "KRW": "韩国",
}

# 指标名映射（key 为去掉货币前缀后的英文原名，已还原逗号）
# 规则：不要在这些名称里重复地区名（前缀已带），如「日本 央行利率决议」而非「日本 日本央行利率决议」
NAMES = {
    # ===== 中国 =====
    "Consumer Price Index (MoM)": "居民消费价格指数 CPI（环比）",
    "Consumer Price Index (YoY)": "居民消费价格指数 CPI（同比）",
    "Exports (YoY)": "出口（同比）",
    "Exports (YoY) CNY": "出口（同比，人民币计价）",
    "Fixed Asset Investment (YTD) (YoY)": "固定资产投资（年初至今，同比）",
    "Gross Domestic Product (QoQ)": "国内生产总值 GDP（环比）",
    "Gross Domestic Product (YoY)": "国内生产总值 GDP（同比）",
    "House Price Index": "70城住宅销售价格指数",
    "Imports (YoY)": "进口（同比）",
    "Imports (YoY) CNY": "进口（同比，人民币计价）",
    "Industrial Production (YoY)": "规模以上工业增加值（同比）",
    "M2 Money Supply (YoY)": "M2 货币供应（同比）",
    "NBS Manufacturing PMI": "官方制造业 PMI",
    "NBS Non-Manufacturing PMI": "官方非制造业 PMI",
    "New Loans": "新增人民币贷款",
    "PBoC Interest Rate Decision": "央行利率决议",
    "Producer Price Index (YoY)": "工业生产者出厂价格 PPI（同比）",
    "RatingDog Manufacturing PMI": "财新制造业 PMI",
    "RatingDog Services PMI": "财新服务业 PMI",
    "Retail Sales (YoY)": "社会消费品零售总额（同比）",
    "Trade Balance CNY": "贸易帐（人民币计价）",
    "Trade Balance USD": "贸易帐（美元计价）",

    # ===== 欧元区 =====
    "Core Harmonized Index of Consumer Prices (MoM)": "核心调和 CPI（环比）",
    "Core Harmonized Index of Consumer Prices (YoY)": "核心调和 CPI（同比）",
    "ECB Main Refinancing Operations Rate": "欧洲央行主要再融资利率",
    "ECB Monetary Policy Statement": "欧洲央行货币政策声明",
    "ECB Press Conference": "欧洲央行新闻发布会",
    "ECB Rate On Deposit Facility": "欧洲央行存款便利利率",
    "Employment Change (QoQ)": "就业人数变化（环比）",
    "Gross Domestic Product s.a. (QoQ)": "GDP（季调，环比）",
    "Gross Domestic Product s.a. (YoY)": "GDP（季调，同比）",
    "HCOB Composite PMI": "HCOB 综合 PMI",
    "HCOB Manufacturing PMI": "HCOB 制造业 PMI",
    "HCOB Services PMI": "HCOB 服务业 PMI",
    "Harmonized Index of Consumer Prices (MoM)": "调和 CPI（环比）",
    "Harmonized Index of Consumer Prices (YoY)": "调和 CPI（同比）",
    "Industrial Production s.a. (MoM)": "工业产出（季调，环比）",
    "Producer Price Index (MoM)": "生产者价格指数 PPI（环比）",
    "Producer Price Index (YoY)": "生产者价格指数 PPI（同比）",
    "Retail Sales (MoM)": "零售销售（环比）",
    "Retail Sales (YoY)": "零售销售（同比）",
    "Unemployment Rate": "失业率",

    # ===== 日本 =====
    "Adjusted Merchandise Trade Balance": "商品贸易帐（季调）",
    "BoJ Governor Ueda speech": "央行行长植田和男讲话",
    "BoJ Interest Rate Decision": "央行利率决议",
    "BoJ Monetary Policy Meeting Minutes": "央行货币政策会议纪要",
    "BoJ Monetary Policy Statement": "央行货币政策声明",
    "BoJ Outlook Report": "央行展望报告",
    "BoJ Press Conference": "央行新闻发布会",
    "Gross Domestic Product Annualized": "GDP（年化）",
    "Gross Domestic Product Deflator (YoY)": "GDP 平减指数（同比）",
    "Merchandise Trade Balance Total": "商品贸易帐总额",
    "National CPI ex Food, Energy (YoY)": "全国 CPI（除食品和能源，同比）",
    "National CPI ex Fresh Food (YoY)": "全国 CPI（除生鲜食品，同比）",
    "National Consumer Price Index (YoY)": "全国 CPI（同比）",
    "Tankan Large All Industry Capex": "短观大型全产业资本支出",
    "Tankan Large Manufacturing Index": "短观大型制造业指数",
    "Tankan Large Manufacturing Outlook": "短观大型制造业前景",
    "Tokyo CPI ex Food, Energy (YoY)": "东京 CPI（除食品和能源，同比）",
    "Tokyo CPI ex Fresh Food (YoY)": "东京 CPI（除生鲜食品，同比）",
    "Tokyo Consumer Price Index (YoY)": "东京 CPI（同比）",

    # ===== 韩国 =====
    "BoK Interest Rate Decision": "央行利率决议",
    "Gross Domestic Product Growth (QoQ)": "GDP 增长（环比）",

    # ===== 美国 =====
    "ADP Employment Change": "ADP 就业人数变化",
    "ADP Employment Change 4-week average": "ADP 就业人数变化（4周均值）",
    "Average Hourly Earnings (MoM)": "平均时薪（环比）",
    "Average Hourly Earnings (YoY)": "平均时薪（同比）",
    "Chicago PMI": "芝加哥 PMI",
    "Consumer Price Index ex Food & Energy (MoM)": "核心 CPI（环比）",
    "Consumer Price Index ex Food & Energy (YoY)": "核心 CPI（同比）",
    "Core Personal Consumption Expenditures (QoQ)": "核心 PCE 物价指数（季度环比）",
    "Core Personal Consumption Expenditures - Price Index (MoM)": "核心 PCE 物价指数（月度环比）",
    "Core Personal Consumption Expenditures - Price Index (YoY)": "核心 PCE 物价指数（同比）",
    "Employment Cost Index": "就业成本指数",
    "FOMC Economic Projections": "FOMC 经济预测",
    "FOMC Minutes": "FOMC 会议纪要",
    "FOMC Press Conference": "美联储新闻发布会",
    "Fed Interest Rate Decision": "美联储利率决议",
    "Fed Monetary Policy Statement": "美联储货币政策声明",
    "Gross Domestic Product Price Index": "GDP 平减指数",
    "ISM Manufacturing PMI": "ISM 制造业 PMI",
    "ISM Services PMI": "ISM 服务业 PMI",
    "Industrial Production (MoM)": "工业产出（环比）",
    "Initial Jobless Claims": "初请失业金人数",
    "Interest Rate Projections - 1st year": "利率预测（第 1 年）",
    "Interest Rate Projections - 2nd year": "利率预测（第 2 年）",
    "Interest Rate Projections - 3rd year": "利率预测（第 3 年）",
    "Interest Rate Projections - Current": "利率预测（当前）",
    "Interest Rate Projections - Longer": "利率预测（长期）",
    "JOLTS Job Openings": "JOLTS 职位空缺",
    "Michigan Consumer Sentiment Index": "密歇根大学消费者信心指数",
    "Nonfarm Payrolls": "非农就业人数",
    "Personal Consumption Expenditures - Price Index (MoM)": "PCE 物价指数（月度环比）",
    "Personal Consumption Expenditures - Price Index (YoY)": "PCE 物价指数（同比）",
    "Personal Consumption Expenditures Prices (QoQ)": "PCE 物价指数（季度环比）",
    "Producer Price Index ex Food & Energy (MoM)": "核心 PPI（环比）",
    "Producer Price Index ex Food & Energy (YoY)": "核心 PPI（同比）",
    "Retail Sales (MoM)": "零售销售（环比）",
    "Retail Sales Control Group": "零售销售（核心对照组）",
    "Retail Sales ex Autos (MoM)": "零售销售（除汽车，环比）",
    "S&P Global Composite PMI": "标普全球综合 PMI",
    "S&P Global Manufacturing PMI": "标普全球制造业 PMI",
    "S&P Global Services PMI": "标普全球服务业 PMI",
}

# 统计局补充事件的标题规范化（原样已是中文，这里统一加地区前缀）
NBS_OVERRIDES = {
    "国民经济运行情况(季度/月度GDP)": "国民经济运行情况",
    "统计公报": "统计公报",
    "季度主要行业增加值": "季度主要行业增加值",
    "官方PMI": "官方采购经理指数 PMI",
    "居民消费价格指数CPI": "居民消费价格指数 CPI",
    "工业生产者价格指数PPI": "工业生产者出厂价格 PPI",
    "规模以上工业增加值": "规模以上工业增加值",
    "能源生产情况": "能源生产情况",
    "固定资产投资": "固定资产投资（年初至今）",
    "房地产开发和销售": "房地产开发和销售",
    "社会消费品零售总额": "社会消费品零售总额",
    "全国居民收支情况": "全国居民收支情况",
    "工业产能利用率": "工业产能利用率",
    "70城商品住宅销售价格指数": "70城住宅销售价格指数",
    "工业企业利润(工业经济效益)": "工业企业利润",
    "文化及相关产业": "文化及相关产业",
}


def translate(summary):
    """把一条 SUMMARY 转成中文。无法识别时原样返回。"""
    s = summary.replace("\\,", ",").strip()

    # 统计局补充事件：形如 "CNY 国民经济运行情况(季度/月度GDP)" 或纯中文
    for code, zh in PREFIX.items():
        if s.startswith(code + " "):
            rest = s[len(code) + 1:].strip()
            if rest in NAMES:
                return f"{zh} {NAMES[rest]}"
            if rest in NBS_OVERRIDES:
                return f"{zh} {NBS_OVERRIDES[rest]}"
            return f"{zh} {rest}"
        # 统计局事件可能没有货币前缀，直接是中文
    if s in NBS_OVERRIDES:
        return f"中国 {NBS_OVERRIDES[s]}"

    # 纯中文（统计局旧格式，带 CNY 前缀但已中文）
    for prefix in ("CNY ",):
        if s.startswith(prefix):
            rest = s[len(prefix):].strip()
            if rest in NBS_OVERRIDES:
                return f"中国 {NBS_OVERRIDES[rest]}"
            return f"中国 {rest}"

    if s in NAMES:
        return NAMES[s]
    return s


def stats():
    """统计未翻译项，供构建时自检。"""
    return len(NAMES)