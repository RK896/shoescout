from datetime import timedelta

from catalog import (buy_signal, calculate_discount, daily_best_prices, derive_fields, matches_variant_filters,
                     normalize_size, normalize_width, prepare_shoe_response)
from tests.conftest import NOW, history, make_shoe


def test_normalize_size_handles_fractions():
    assert normalize_size("10 1/2") == normalize_size("10½") == normalize_size("10.5") == "10.5"


def test_normalize_width_buckets():
    assert normalize_width("2E") == "wide"
    assert normalize_width("D") == "standard"
    assert normalize_width("B") == "narrow"


def test_daily_best_prices_takes_lowest_retailer_per_day():
    entries = history("A", [120, 110]) + history("B", [100, 130])
    assert [v for _, v in daily_best_prices(entries)] == [100, 110]


def test_derive_fields_flags_all_time_low_and_discount():
    shoe = make_shoe("Pegasus", price=90.0, price_history=history("Running Warehouse", [140] * 40 + [90]))

    derived = derive_fields(shoe, now=NOW)

    assert derived["best_price"] == 90.0
    assert derived["typical_price"] == 140.0
    assert derived["discount_pct"] > 30
    assert derived["is_all_time_low"] is True
    assert derived["buy_signal"]["verdict"] == "buy"
    assert derived["sparkline"][-1] == 90.0


def test_new_shoe_is_not_an_all_time_low():
    shoe = make_shoe("Brand New", price=100.0, price_history=history("Running Warehouse", [100, 100]))
    assert derive_fields(shoe, now=NOW)["is_all_time_low"] is False


def test_buy_signal_wait_when_above_typical_and_drops_often():
    verdict = buy_signal(best_price=130, typical_price=110, is_all_time_low=False, drops_180d=3, days_since_drop=20)
    assert verdict["verdict"] == "wait"
    assert "3 times" in verdict["reason"]


def test_buy_signal_needs_history():
    assert buy_signal(100, None, False, 0, None) is None


def test_derive_fields_counts_price_drops():
    prices = [150] * 10 + [120] * 10 + [150] * 10 + [110] * 10
    derived = derive_fields(make_shoe("X", price=110, price_history=history("Running Warehouse", prices)), now=NOW)
    assert derived["price_drops_180d"] == 2
    assert derived["days_since_drop"] is not None


def test_prepare_shoe_response_strips_heavy_and_internal_fields_without_mutating():
    shoe = make_shoe("Pegasus", price=90.0, embeddings=[0.1] * 384,
                     price_history=history("Running Warehouse", [140] * 40 + [90]),
                     size_variants=[{"size": "10", "available": True}])
    shoe["retailers"][0]["variants"] = [{"size": "10"}]

    shaped = prepare_shoe_response(shoe)

    for field in ("embeddings", "price_history", "size_variants", "size_keys", "derived_at"):
        assert field not in shaped
    assert "variants" not in shaped["retailers"][0]
    assert shaped["discount_pct"] > 0 and shaped["average_price"] == 140.0
    assert "embeddings" in shoe and "variants" in shoe["retailers"][0]


def test_small_discounts_are_hidden_from_cards():
    shoe = {**make_shoe("X"), "derived_at": NOW, "discount_pct": 2.0, "typical_price": 102}
    assert "discount_pct" not in prepare_shoe_response(shoe)


def test_calculate_discount_against_retailer_average():
    shoe = make_shoe("X", price=80.0, price_history=history("Running Warehouse", [100, 100]))
    assert calculate_discount(shoe)["discount_percent"] == 20.0


def test_variant_filters_match_normalized_sizes_and_widths():
    shoe = {"size_variants": [{"size": "10 1/2", "width": "2E"}]}
    assert matches_variant_filters(shoe, size="10.5", width="wide")
    assert not matches_variant_filters(shoe, size="11")


def test_variant_filters_fall_back_to_available_lists():
    shoe = {"available_sizes": ["9"], "available_widths": ["Wide"]}
    assert matches_variant_filters(shoe, size="9", width="wide")
    assert not matches_variant_filters(shoe, width="narrow")


def test_history_older_than_window_does_not_set_typical_price():
    old = history("Running Warehouse", [200] * 5, start=NOW - timedelta(days=400))
    derived = derive_fields(make_shoe("X", price=100, price_history=old), now=NOW)
    assert derived["typical_price"] is None
    assert derived["discount_pct"] is None
