from query_parser import parse_query


def test_extracts_price_terrain_width_gender():
    parsed = parse_query("wide trail shoes under $100 for women")
    assert parsed.filters == {"max_price": 100.0, "width": "wide", "category": "trail", "gender": "womens"}


def test_price_range_and_size():
    parsed = parse_query("daily trainer $80-120 size 10.5")
    assert parsed.filters["min_price"] == 80.0
    assert parsed.filters["max_price"] == 120.0
    assert parsed.filters["size"] == "10.5"
    assert parsed.text == "daily trainer"


def test_mens_does_not_match_inside_womens():
    assert parse_query("women's racer").filters["gender"] == "womens"
    assert parse_query("men's racer").filters["gender"] == "mens"


def test_known_brand_becomes_filter_and_stays_in_text():
    parsed = parse_query("hoka max cushion", known_brands=["HOKA", "Nike"])
    assert parsed.filters["brand"] == "HOKA"
    assert "hoka" in parsed.text.lower()


def test_sale_words_set_min_discount():
    assert parse_query("carbon racer on sale").filters["min_discount"] == 10.0


def test_plain_query_keeps_text():
    parsed = parse_query("pegasus 41")
    assert parsed.filters == {}
    assert parsed.text == "pegasus 41"


def test_filter_only_query_has_empty_text():
    parsed = parse_query("trail shoes under $150")
    assert parsed.text == ""
    assert parsed.filters == {"max_price": 150.0, "category": "trail"}
