"""Offline display aliases for mixed-language visitor history; never rewrite raw visits."""
from collections import Counter


def _aliases(names: dict[str, tuple[str, ...]]) -> dict[str, str]:
    return {name.casefold(): label for label, variants in names.items() for name in variants}


COUNTRIES = _aliases({
    "中国": ("China", "CN", "CHN", "People's Republic of China", "中国大陆", "中华人民共和国"),
    "中国香港": ("Hong Kong", "Hong Kong SAR China", "HK", "香港", "香港特别行政区", "中国香港特别行政区"),
    "中国澳门": ("Macao", "Macau", "Macao SAR China", "MO", "澳门", "澳门特别行政区", "中国澳门特别行政区"),
    "中国台湾": ("Taiwan", "Taiwan, Province of China", "TW", "台湾", "台湾省"),
    "美国": ("United States", "United States of America", "US", "USA", "U.S."),
    "英国": ("United Kingdom", "Great Britain", "UK", "GB"),
    "俄罗斯": ("Russia", "Russian Federation", "RU"),
    "加拿大": ("Canada", "CA"), "德国": ("Germany", "DE"), "波兰": ("Poland", "PL"),
    "比利时": ("Belgium", "BE"), "法国": ("France", "FR"), "日本": ("Japan", "JP"),
    "韩国": ("South Korea", "Korea, Republic of", "Republic of Korea", "KR"),
    "新加坡": ("Singapore", "SG"), "澳大利亚": ("Australia", "AU", "澳洲"),
    "新西兰": ("New Zealand", "NZ"), "印度": ("India", "IN"), "泰国": ("Thailand", "TH"),
    "马来西亚": ("Malaysia", "MY"), "越南": ("Vietnam", "Viet Nam", "VN"),
    "印度尼西亚": ("Indonesia", "ID", "印尼"), "菲律宾": ("Philippines", "PH"),
    "巴西": ("Brazil", "BR"), "墨西哥": ("Mexico", "MX"), "阿根廷": ("Argentina", "AR"),
    "南非": ("South Africa", "ZA"), "阿联酋": ("United Arab Emirates", "AE"),
    "意大利": ("Italy", "IT"), "荷兰": ("Netherlands", "NL"), "西班牙": ("Spain", "ES"),
    "葡萄牙": ("Portugal", "PT"), "爱尔兰": ("Ireland", "IE"), "瑞士": ("Switzerland", "CH"),
    "奥地利": ("Austria", "AT"), "瑞典": ("Sweden", "SE"), "丹麦": ("Denmark", "DK"),
    "芬兰": ("Finland", "FI"), "挪威": ("Norway", "NO"), "乌克兰": ("Ukraine", "UA"),
    "捷克": ("Czechia", "Czech Republic", "CZ"), "土耳其": ("Turkey", "Türkiye", "TR"),
    "未知地区": ("Unknown", "Unknown Region", "未知"),
})

PROVINCES = _aliases({
    "北京": ("Beijing", "北京市"), "上海": ("Shanghai", "上海市"),
    "重庆": ("Chongqing", "重庆市"), "天津": ("Tianjin", "天津市"),
    "内蒙古": ("Inner Mongolia", "Nei Mongol", "内蒙古自治区"),
    "广西": ("Guangxi", "Guangxi Zhuang Autonomous Region", "广西壮族自治区"),
    "西藏": ("Tibet", "Xizang", "西藏自治区"), "宁夏": ("Ningxia", "宁夏回族自治区"),
    "新疆": ("Xinjiang", "Xinjiang Uyghur Autonomous Region", "新疆维吾尔自治区"),
    "香港": ("Hong Kong", "香港特别行政区", "中国香港"), "澳门": ("Macao", "Macau", "澳门特别行政区", "中国澳门"),
    "葵青区": ("Kwai Tsing District", "Kwai Tsing", "葵青"),
    "魁北克省": ("Quebec", "Québec", "魁北克"), "安大略省": ("Ontario", "安大略"),
    "不列颠哥伦比亚省": ("British Columbia", "不列颠哥伦比亚"), "艾伯塔省": ("Alberta", "艾伯塔"),
    "哥伦比亚特区": ("District of Columbia", "Washington D.C."),
    "英格兰": ("England",), "苏格兰": ("Scotland",), "威尔士": ("Wales",),
    "东京": ("Tokyo", "东京都"), "大阪": ("Osaka", "大阪府"), "首尔": ("Seoul",),
    "新加坡": ("Singapore",), "未知地区": ("Unknown", "Unknown Region", "未知"),
})

_CHINESE_PROVINCES = {
    "Anhui": "安徽", "Fujian": "福建", "Gansu": "甘肃", "Guangdong": "广东", "Guizhou": "贵州",
    "Hainan": "海南", "Hebei": "河北", "Heilongjiang": "黑龙江", "Henan": "河南", "Hubei": "湖北",
    "Hunan": "湖南", "Jiangsu": "江苏", "Jiangxi": "江西", "Jilin": "吉林", "Liaoning": "辽宁",
    "Qinghai": "青海", "Shaanxi": "陕西", "Shandong": "山东", "Shanxi": "山西", "Sichuan": "四川",
    "Taiwan": "台湾", "Yunnan": "云南", "Zhejiang": "浙江",
}
for english, label in _CHINESE_PROVINCES.items():
    PROVINCES.update(_aliases({label: (english, english + " Province", label + "省")}))

_US_STATES = {
    "Alabama": "阿拉巴马", "Alaska": "阿拉斯加", "Arizona": "亚利桑那", "Arkansas": "阿肯色",
    "California": "加利福尼亚", "Colorado": "科罗拉多", "Connecticut": "康涅狄格", "Delaware": "特拉华",
    "Florida": "佛罗里达", "Georgia": "佐治亚", "Hawaii": "夏威夷", "Idaho": "爱达荷",
    "Illinois": "伊利诺伊", "Indiana": "印第安纳", "Iowa": "艾奥瓦", "Kansas": "堪萨斯",
    "Kentucky": "肯塔基", "Louisiana": "路易斯安那", "Maine": "缅因", "Maryland": "马里兰",
    "Massachusetts": "马萨诸塞", "Michigan": "密歇根", "Minnesota": "明尼苏达", "Mississippi": "密西西比",
    "Missouri": "密苏里", "Montana": "蒙大拿", "Nebraska": "内布拉斯加", "Nevada": "内华达",
    "New Hampshire": "新罕布什尔", "New Jersey": "新泽西", "New Mexico": "新墨西哥", "New York": "纽约",
    "North Carolina": "北卡罗来纳", "North Dakota": "北达科他", "Ohio": "俄亥俄", "Oklahoma": "俄克拉何马",
    "Oregon": "俄勒冈", "Pennsylvania": "宾夕法尼亚", "Rhode Island": "罗得岛", "South Carolina": "南卡罗来纳",
    "South Dakota": "南达科他", "Tennessee": "田纳西", "Texas": "得克萨斯", "Utah": "犹他",
    "Vermont": "佛蒙特", "Virginia": "弗吉尼亚", "Washington": "华盛顿", "West Virginia": "西弗吉尼亚",
    "Wisconsin": "威斯康星", "Wyoming": "怀俄明",
}
for english, label in _US_STATES.items():
    PROVINCES.update(_aliases({label + "州": (english, english + " State", label)}))


def top_regions(rows, aliases: dict[str, str]) -> list[dict[str, str | int]]:
    # Merge historical English and Chinese spellings before applying the top-10 limit.
    totals = Counter()
    for raw_name, count in rows:
        name = " ".join((raw_name or "").split())
        if name:
            totals[aliases.get(name.casefold(), name)] += count
    ranked = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    return [{"name": name, "count": count} for name, count in ranked[:10]]
