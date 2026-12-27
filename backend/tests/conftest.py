import os
import sys
from datetime import datetime, timedelta, timezone

import mongomock
import mongomock.collection
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db  # noqa: E402
import ttl_cache  # noqa: E402
from rate_limit import limiter  # noqa: E402
from vector_index import shoe_index  # noqa: E402

NOW = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)

# pymongo >= 4.11 passes `sort=` to bulk update builders; mongomock 4.3 doesn't accept it yet.
_original_add_update = mongomock.collection.BulkOperationBuilder.add_update


def _add_update_ignoring_sort(self, *args, sort=None, **kwargs):
    return _original_add_update(self, *args, **kwargs)


mongomock.collection.BulkOperationBuilder.add_update = _add_update_ignoring_sort


@pytest.fixture
def mongo(monkeypatch):
    """A fresh in-memory database wired into db.get_db / get_collection."""
    database = mongomock.MongoClient()["shoe_scout"]
    db.ensure_indexes(database)
    monkeypatch.setattr(db, "_db", database)
    monkeypatch.setattr(db, "_indexes_ensured", True)
    ttl_cache.clear()
    shoe_index.invalidate()
    limiter.reset()
    yield database
    ttl_cache.clear()
    shoe_index.invalidate()


def history(retailer, prices, start=NOW - timedelta(days=60), step_days=1):
    """price_history entries, one per day, oldest first."""
    return [
        {"retailer": retailer, "price": f"${p:.2f}", "price_value": p, "timestamp": start + timedelta(days=i * step_days)}
        for i, p in enumerate(prices)
    ]


def make_shoe(model, brand="Nike", price=100.0, retailer="Running Warehouse", **extra):
    return {
        "model": model,
        "brand": brand,
        "image": "https://img.example/x.jpg",
        "retailers": [{"retailer": retailer, "price": f"${price:.2f}", "link": f"https://shop.example/{model}",
                       "last_seen": NOW}],
        **extra,
    }


@pytest.fixture(autouse=True)
def email_features_on(monkeypatch):
    """Existing alert/hunt tests exercise the feature; the off-switch has its own test."""
    monkeypatch.setenv("EMAIL_FEATURES", "on")
