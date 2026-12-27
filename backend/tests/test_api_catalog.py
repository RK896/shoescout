from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import embeddings
import main
from maintenance import refresh_derived_fields
from tests.conftest import NOW, history, make_shoe

client = TestClient(main.app)


@pytest.fixture
def catalog(mongo):
    shoes = [
        make_shoe("Nike Pegasus 41", "Nike", 90.0, genders=["Men"], category="road",
                  price_history=history("Running Warehouse", [140] * 40 + [90]),
                  size_variants=[{"size": "10.5", "width": "2E", "available": True}],
                  embeddings=[1.0, 0.0, 0.0]),
        make_shoe("Brooks Ghost 16", "Brooks", 120.0, genders=["Women"], category="road",
                  price_history=history("Running Warehouse", [130] * 40),
                  embeddings=[0.0, 1.0, 0.0]),
        make_shoe("HOKA Speedgoat 6", "HOKA", 155.0, "Zappos", genders=["Men"], category="trail",
                  price_history=history("Zappos", [155] * 40),
                  embeddings=[0.9, 0.1, 0.0]),
        {"model": "Delisted Shoe", "brand": "Nike", "retailers": []},
    ]
    mongo["shoes"].insert_many(shoes)
    refresh_derived_fields(mongo["shoes"], now=NOW)
    return mongo


def test_shoes_hides_delisted_and_heavy_fields(catalog):
    body = client.get("/shoes").json()
    models = {s["model"] for s in body["shoes"]}
    assert "Delisted Shoe" not in models and body["total"] == 3
    for shoe in body["shoes"]:
        assert "price_history" not in shoe and "embeddings" not in shoe


@pytest.mark.parametrize("params,expected", [
    ({"brand": "nike,hoka"}, {"Nike Pegasus 41", "HOKA Speedgoat 6"}),
    ({"max_price": 125}, {"Nike Pegasus 41", "Brooks Ghost 16"}),
    ({"category": "trail"}, {"HOKA Speedgoat 6"}),
    ({"gender": "womens"}, {"Brooks Ghost 16"}),
    ({"size": "10 1/2", "width": "wide"}, {"Nike Pegasus 41"}),
    ({"min_discount": 20}, {"Nike Pegasus 41"}),
    ({"all_time_low": "true"}, {"Nike Pegasus 41", "Brooks Ghost 16"}),
    ({"retailer": "zappos"}, {"HOKA Speedgoat 6"}),
])
def test_shoes_filters_run_server_side(catalog, params, expected):
    body = client.get("/shoes", params=params).json()
    assert {s["model"] for s in body["shoes"]} == expected


def test_shoes_sort_by_price(catalog):
    body = client.get("/shoes", params={"sort": "price_desc"}).json()
    assert [s["best_price"] for s in body["shoes"]] == [155.0, 120.0, 90.0]


def test_shoes_rejects_unknown_sort_and_huge_pages(catalog):
    assert client.get("/shoes", params={"sort": "evil"}).status_code == 422
    assert client.get("/shoes", params={"limit": 1000}).status_code == 422


def test_search_ranks_semantically_and_applies_parsed_filters(catalog):
    with patch.object(embeddings, "encode_query_via_api", return_value=[1.0, 0.0, 0.0]):
        body = client.get("/search", params={"q": "fast shoe under $100"}).json()
    assert body["filters"] == {"max_price": 100.0}
    assert [s["model"] for s in body["shoes"]] == ["Nike Pegasus 41"]


def test_search_falls_back_to_text_without_embeddings(catalog):
    with patch.object(embeddings, "encode_query_via_api", return_value=None):
        body = client.get("/search", params={"q": "speedgoat"}).json()
    assert [s["model"] for s in body["shoes"]] == ["HOKA Speedgoat 6"]


def test_search_empty_query(catalog):
    assert client.get("/search", params={"q": ""}).json()["shoes"] == []


def test_similar_uses_vector_index(catalog):
    body = client.get("/shoes/Nike Pegasus 41/similar", params={"limit": 1}).json()
    assert [s["model"] for s in body] == ["HOKA Speedgoat 6"]


def test_similar_unknown_shoe_404(catalog):
    assert client.get("/shoes/Nope/similar").status_code == 404


def test_deals_keep_legacy_deal_info_shape(catalog):
    [deal] = client.get("/deals").json()
    assert deal["model"] == "Nike Pegasus 41"
    assert deal["deal_info"]["current_price"] == 90.0
    assert deal["deal_info"]["discount_percent"] > 30


def test_shoe_detail_includes_review_count(catalog):
    catalog["reviews"].insert_one({"shoe_model": "Brooks Ghost 16", "reviews": [{"post_url": "a"}, {"post_url": "b"}]})
    body = client.get("/shoe", params={"model": "Brooks Ghost 16"}).json()
    assert body["review_count"] == 2 and body["best_price"] == 120.0
    assert client.get("/shoe", params={"model": "Nope"}).status_code == 404


def test_brands_and_stats(catalog):
    catalog["scraper_runs"].insert_one({"scraper": "x", "status": "success", "finished_at": NOW})
    brands = client.get("/brands").json()
    assert {b["brand"] for b in brands["brands"]} == {"Nike", "Brooks", "HOKA"}
    stats = client.get("/stats").json()
    assert stats["shoe_count"] == 3 and stats["deal_count"] == 1
    assert stats["retailers"] == ["Running Warehouse", "Zappos"]


def test_price_history_newest_first(catalog):
    body = client.get("/shoes/Brooks Ghost 16/price-history").json()
    stamps = [h["timestamp"] for h in body["history"]]
    assert stamps == sorted(stamps, reverse=True)


def test_reviews_are_read_only_sorted_and_limited(catalog):
    catalog["reviews"].insert_one({"shoe_model": "Brooks Ghost 16", "reviews": [
        {"post_url": "a", "post_score": 1, "post_text": "long body", "summary": "ok"},
        {"post_url": "b", "post_score": 9, "summary": "great"},
    ]})
    with patch("anthropic.Anthropic") as claude:
        body = client.get("/reviews", params={"shoe_model": "Brooks Ghost 16", "limit": 1}).json()
    claude.assert_not_called()
    assert body == [{"post_url": "b", "post_score": 9, "summary": "great"}]


def test_health_reports_connected(mongo):
    assert client.get("/health").json()["status"] == "healthy"


def test_security_headers_present(mongo):
    res = client.get("/")
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"


def test_filter_only_search_returns_matches_without_text(catalog):
    with patch.object(embeddings, "encode_query_via_api") as encode:
        body = client.get("/search", params={"q": "trail shoes under $200"}).json()
    encode.assert_not_called()
    assert [s["model"] for s in body["shoes"]] == ["HOKA Speedgoat 6"]


def test_text_fallback_relaxes_to_any_word(catalog):
    with patch.object(embeddings, "encode_query_via_api", return_value=None):
        body = client.get("/search", params={"q": "speedgoat zzzz"}).json()
    assert [s["model"] for s in body["shoes"]] == ["HOKA Speedgoat 6"]


def test_size_filter_respects_gender_of_the_variant(mongo):
    from maintenance import refresh_derived_fields
    mongo["shoes"].insert_one({**make_shoe("Saucony Triumph 24", "Saucony"), "genders": ["Men", "Women"],
        "size_variants": [{"size": "10", "gender": "Men", "available": True},
                          {"size": "8", "gender": "Women", "available": True},
                          {"size": "11", "gender": "Women", "available": False}]})
    refresh_derived_fields(mongo["shoes"], now=NOW)
    def models(**params):
        return [s["model"] for s in client.get("/shoes", params=params).json()["shoes"]]
    assert models(size="10") == ["Saucony Triumph 24"]
    assert models(size="10", gender="mens") == ["Saucony Triumph 24"]
    assert models(size="10", gender="womens") == []
    assert models(size="8", gender="womens") == ["Saucony Triumph 24"]
