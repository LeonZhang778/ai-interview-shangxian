from app.modules.backoffice.geo_names import COUNTRIES, PROVINCES, top_regions


def test_visitor_dashboard_translates_historical_locations():
    countries = ["China", "United States", "Hong Kong", "Canada", "Germany", "Poland",
                 "United Kingdom", "Russia", "Belgium", "France"]
    provinces = ["Jiangxi", "Zhejiang", "Kwai Tsing District", "Hebei", "Guangdong",
                 "Virginia", "Washington", "Beijing", "Quebec", "New York"]
    for names, aliases, expected in (
        (countries, COUNTRIES, "中国 美国 中国香港 加拿大 德国 波兰 英国 俄罗斯 比利时 法国"),
        (provinces, PROVINCES, "江西 浙江 葵青区 河北 广东 弗吉尼亚州 华盛顿州 北京 魁北克省 纽约州"),
    ):
        ranked = top_regions([(name, 10 - i) for i, name in enumerate(names)], aliases)
        assert [item["name"] for item in ranked] == expected.split()
        assert [item["count"] for item in ranked] == list(range(10, 0, -1))


def test_visitor_dashboard_merges_before_ranking_and_keeps_unknown_names():
    rows = [(f"Region {i}", 5) for i in range(10)]
    rows += [("  United   STATES ", 3), ("美国", 4), ("usa", 1), (" ", 10), (None, 11)]
    result = top_regions(rows, COUNTRIES)
    assert len(result) == 10
    assert result[0] == {"name": "美国", "count": 8}
    assert result[1] == {"name": "Region 0", "count": 5}
    assert top_regions(reversed(rows), COUNTRIES) == result
    assert top_regions([], COUNTRIES) == []
    assert top_regions([("江西省", 3), ("江西", 1), ("Jiangxi Province", 4),
                        ("Québec", 1), ("Quebec", 2), ("魁北克省", 2)], PROVINCES) == [
        {"name": "江西", "count": 8}, {"name": "魁北克省", "count": 5},
    ]
