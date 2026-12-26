from datetime import datetime, timezone

import main

HEAVY_FIELDS = ("embeddings", "price_history")


def _shoe():
    ts = datetime(2026, 12, 1, tzinfo=timezone.utc)
    return {
        "model": "Pegasus 41",
        "brand": "Nike",
        "embeddings": [0.1] * 384,
        "retailers": [{"retailer": "Nike", "price": "$100.00", "link": "l"}],
        "price_history": [
            {"retailer": "Nike", "price_value": 140.0, "timestamp": ts},
            {"retailer": "Nike", "price_value": 140.0, "timestamp": ts},
        ],
    }


def test_prepare_shoe_response_strips_heavy_fields_and_keeps_discount():
    shoe = main._prepare_shoe_response(_shoe())

    for field in HEAVY_FIELDS:
        assert field not in shoe
    assert shoe["discount_pct"] > 0


def test_shoes_for_response_matches_prepare_and_does_not_mutate_input():
    original = _shoe()

    [shoe] = main._shoes_for_response([original])

    for field in HEAVY_FIELDS:
        assert field not in shoe
    assert "discount_pct" in shoe
    assert "embeddings" in original
