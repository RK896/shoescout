"""
Post-scrape maintenance jobs, run by scrape_runner (never on a request path).

- sweep_stale_retailers: drop retailer listings not seen for STALE_RETAILER_DAYS,
  so delisted products and dead links age out.
- refresh_derived_fields: recompute best price / deal quality / sparkline per shoe
  and store them, so the API can filter and sort in Mongo without price_history.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from pymongo import UpdateOne

from catalog import STALE_RETAILER_DAYS, derive_fields

BULK_CHUNK = 500
_DERIVE_PROJECTION = {"_id": 1, "retailers": 1, "price_history": 1, "size_variants": 1,
                      "variants": 1, "available_sizes": 1, "available_widths": 1}


def sweep_stale_retailers(collection, now: Optional[datetime] = None) -> int:
    """Remove retailer entries older than the staleness window. Returns shoes touched.

    Legacy entries without last_seen get stamped now, which gives them one full
    window to be re-scraped before they can expire.
    """
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=STALE_RETAILER_DAYS)
    legacy = [
        UpdateOne({"_id": doc["_id"]}, {"$set": {"retailers": [
            {**retailer, "last_seen": retailer.get("last_seen") or now} for retailer in doc["retailers"]
        ]}})
        for doc in collection.find({"retailers": {"$elemMatch": {"last_seen": {"$exists": False}}}},
                                   {"_id": 1, "retailers": 1})
    ]
    _flush(collection, legacy)
    result = collection.update_many(
        {"retailers.last_seen": {"$lt": cutoff}},
        {"$pull": {"retailers": {"last_seen": {"$lt": cutoff}}}},
    )
    return result.modified_count


def _flush(collection, operations: list) -> int:
    if not operations:
        return 0
    return collection.bulk_write(operations, ordered=False).modified_count


def refresh_derived_fields(collection, now: Optional[datetime] = None) -> int:
    """Recompute and store derived price fields for every shoe. Returns docs modified."""
    now = now or datetime.now(timezone.utc)
    modified, batch = 0, []
    for shoe in collection.find({}, _DERIVE_PROJECTION):
        batch.append(UpdateOne({"_id": shoe["_id"]}, {"$set": derive_fields(shoe, now=now)}))
        if len(batch) >= BULK_CHUNK:
            modified += _flush(collection, batch)
            batch = []
    return modified + _flush(collection, batch)


# ---------------------------------------------------------------------------
# Review aggregates (shown on cards and given to the chat agent)
# ---------------------------------------------------------------------------

MIN_FIT_VOTES = 2


def summarize_reviews(reviews: list) -> dict:
    """Count, % positive, reported lifespan and fit consensus from enriched reviews."""
    sentiments = [r.get("sentiment") for r in reviews if r.get("sentiment") in ("positive", "mixed", "negative")]
    miles = sorted(int(r["miles_reported"]) for r in reviews
                   if isinstance(r.get("miles_reported"), (int, float)) and 0 < r["miles_reported"] < 3000)
    fits: dict = {}
    for review in reviews:
        if review.get("fit"):
            fits[review["fit"]] = fits.get(review["fit"], 0) + 1
    top_fit = max(fits.items(), key=lambda item: item[1]) if fits else None
    return {
        "count": len(reviews),
        "positive_pct": round(100 * sentiments.count("positive") / len(sentiments)) if sentiments else None,
        "median_miles": miles[len(miles) // 2] if miles else None,
        "miles_reports": len(miles),
        "fit": top_fit[0] if top_fit and top_fit[1] >= MIN_FIT_VOTES else None,
        "fit_pct": round(100 * top_fit[1] / sum(fits.values())) if top_fit and top_fit[1] >= MIN_FIT_VOTES else None,
    }


def refresh_review_stats(database) -> int:
    operations = [
        UpdateOne({"model": doc["shoe_model"]}, {"$set": {"review_stats": summarize_reviews(doc.get("reviews") or [])}})
        for doc in database["reviews"].find({}, {"_id": 0, "shoe_model": 1, "reviews": 1})
        if doc.get("shoe_model")
    ]
    return _flush(database["shoes"], operations)


# ---------------------------------------------------------------------------
# Price index: "the S&P 500 of running shoes"
# ---------------------------------------------------------------------------

INDEX_BASKET_SIZE = 100
INDEX_DAYS = 90


def price_index_series(shoes: list, today, days: int = INDEX_DAYS) -> list:
    """Average best price per day across a basket, rebased so the first day = 100."""
    from catalog import daily_best_prices
    start = today - timedelta(days=days)
    per_day: dict = {}
    for shoe in shoes:
        for day, value in daily_best_prices(shoe.get("price_history")):
            if day >= start:
                per_day.setdefault(day, []).append(value)
    points = [(day, sum(values) / len(values)) for day, values in sorted(per_day.items())]
    if not points:
        return []
    base = points[0][1]
    return [{"date": day.isoformat(), "value": round(100 * value / base, 1)} for day, value in points]


def compute_price_index(database, now: Optional[datetime] = None) -> dict:
    now = now or datetime.now(timezone.utc)
    basket = list(database["shoes"].find(
        {"retailers.0": {"$exists": True}}, {"_id": 0, "price_history": 1}
    ).sort([("retailer_count", -1), ("model", 1)]).limit(INDEX_BASKET_SIZE))
    series = price_index_series(basket, now.date())
    month_ago = [p for p in series if p["date"] <= (now.date() - timedelta(days=30)).isoformat()]
    change_30d = None
    if series and month_ago:
        change_30d = round((series[-1]["value"] - month_ago[-1]["value"]) / month_ago[-1]["value"] * 100, 1)
    doc = {"series": series, "change_30d": change_30d, "basket_size": len(basket), "updated_at": now}
    database["site_stats"].update_one({"_id": "price_index"}, {"$set": doc}, upsert=True)
    return doc


# ---------------------------------------------------------------------------
# Shoe Galaxy: 2-D projection of embedding space (PCA, no extra dependencies)
# ---------------------------------------------------------------------------

def project_2d(vectors):
    """Center and project onto the top two principal components, scaled to [-1, 1]."""
    import numpy as np
    matrix = np.asarray(vectors, dtype=np.float32)
    matrix = matrix - matrix.mean(axis=0)
    _, _, components = np.linalg.svd(matrix, full_matrices=False)
    coords = matrix @ components[:2].T
    scale = np.abs(coords).max(axis=0)
    scale[scale == 0] = 1.0
    return (coords / scale).round(4).tolist()


def compute_galaxy(database, now: Optional[datetime] = None) -> int:
    shoes = list(database["shoes"].find(
        {"embeddings": {"$ne": None}, "retailers.0": {"$exists": True}},
        {"_id": 0, "model": 1, "brand": 1, "embeddings": 1, "best_price": 1, "discount_pct": 1, "category": 1},
    ))
    shoes = [s for s in shoes if s.get("embeddings")]
    if len(shoes) < 3:
        return 0
    coords = project_2d([s["embeddings"] for s in shoes])
    points = [
        {"model": s["model"], "brand": s.get("brand"), "x": x, "y": y, "price": s.get("best_price"),
         "discount": s.get("discount_pct"), "category": s.get("category")}
        for s, (x, y) in zip(shoes, coords)
    ]
    database["site_stats"].update_one(
        {"_id": "galaxy"}, {"$set": {"points": points, "updated_at": now or datetime.now(timezone.utc)}}, upsert=True
    )
    return len(points)


def migrate_legacy_alerts(database) -> int:
    """Alerts created before double opt-in have no status: active ones stay live."""
    alerts = database["alerts"]
    active = alerts.update_many({"status": {"$exists": False}, "active": True}, {"$set": {"status": "active"}})
    alerts.update_many({"status": {"$exists": False}}, {"$set": {"status": "cancelled"}})
    return active.modified_count
