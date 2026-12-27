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
from catalog_query import LISTED
from classify import is_shoe

BULK_CHUNK = 500
_DERIVE_PROJECTION = {"_id": 1, "retailers": 1, "price_history": 1, "size_variants": 1,
                      "variants": 1, "available_sizes": 1, "available_widths": 1, "colorways": 1}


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
        dict(LISTED), {"_id": 0, "price_history": 1}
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
        {"embeddings": {"$ne": None}, **LISTED},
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


def hide_non_shoes(collection) -> int:
    """Flag accessories already in the catalog (reversible: unset `hidden`)."""
    ids = [doc["_id"] for doc in collection.find({"hidden": {"$ne": True}}, {"_id": 1, "model": 1}) if not is_shoe(doc)]
    if not ids:
        return 0
    return collection.update_many({"_id": {"$in": ids}}, {"$set": {"hidden": True, "hidden_reason": "not_a_shoe"}}).modified_count


# ---------------------------------------------------------------------------
# Identity merge: one document per shoe (colorways, naming variants, brands)
# ---------------------------------------------------------------------------

MAX_HISTORY_AFTER_MERGE = 2000


def _merge_retailers(docs: list) -> list:
    """Per retailer keep the cheapest current listing (latest last_seen breaks ties)."""
    from ingest import parse_price
    best: dict = {}
    for doc in docs:
        for entry in doc.get("retailers") or []:
            name = entry.get("retailer")
            current = best.get(name)
            if current is None or parse_price(entry.get("price")) < parse_price(current.get("price")):
                best[name] = entry
    return list(best.values())


def _colorways_from_docs(docs: list) -> list:
    """Colorway entries rebuilt from whole documents (one doc used to be one colorway)."""
    from catalog import current_best
    from colorways import merge_colorways
    from identity import color_buckets, identify
    entries = []
    for doc in docs:
        name = identify(doc.get("brand"), doc.get("model")).get("colorway")
        if not name:
            continue
        price, retailer, link = current_best(doc.get("retailers"))
        entries.append({"name": name, "colors": color_buckets(name), "image": doc.get("image"), "retailer": retailer,
                        "price": f"${price:.2f}" if price else None, "price_value": price, "link": link,
                        "last_seen": None})
    return merge_colorways(next((d.get("colorways") for d in docs if d.get("colorways")), []), entries)


def _merged_document(docs: list, identity: dict) -> dict:
    """Fields for the surviving doc, combining every doc in the group."""
    primary = docs[0]
    identity = {k: v for k, v in identity.items() if k != "colorway"}
    history = sorted((e for d in docs for e in d.get("price_history") or []),
                     key=lambda e: str(e.get("timestamp", "")))[-MAX_HISTORY_AFTER_MERGE:]
    genders = {g for d in docs for g in (d.get("genders") or ([d["gender"]] if d.get("gender") else [])) if g}
    from classify import normalize_gender
    genders = sorted({normalize_gender(g) or g for g in genders})
    categories = {d.get("category") for d in docs if d.get("category")}
    aliases = sorted({a for d in docs for a in (d.get("aliases") or []) + [d.get("model")] if a})
    variants = [v for d in docs for v in (d.get("size_variants") or [])]
    sizes = sorted({s for d in docs for s in (d.get("available_sizes") or [])})
    widths = sorted({w for d in docs for w in (d.get("available_widths") or [])})
    return {
        **identity,
        "image": next((d.get("image") for d in docs if d.get("image")), None),
        "retailers": _merge_retailers(docs),
        "price_history": history,
        "genders": genders,
        "category": "trail" if "trail" in categories else (categories.pop() if categories else None),
        "aliases": aliases,
        "size_variants": variants,
        "available_sizes": sizes,
        "available_widths": widths,
        "colorways": _colorways_from_docs(docs),
        "merged_from": sorted({d["model"] for d in docs if d["model"] != identity["model"]} | set(primary.get("merged_from") or [])),
    }


def _repoint_references(database, old_models: list, new_model: str) -> None:
    """Move reviews, alerts and hunts history from merged-away names to the survivor."""
    reviews = database["reviews"]
    for old in old_models:
        doc = reviews.find_one({"shoe_model": old})
        if not doc:
            continue
        for review in doc.get("reviews") or []:
            if not reviews.find_one({"shoe_model": new_model, "reviews.post_url": review.get("post_url")}):
                reviews.update_one({"shoe_model": new_model},
                                   {"$setOnInsert": {"shoe_model": new_model}, "$push": {"reviews": review}},
                                   upsert=True)
        reviews.delete_one({"_id": doc["_id"]})
    database["alerts"].update_many({"shoe_model": {"$in": old_models}}, {"$set": {"shoe_model": new_model}})
    votes = database["votes"]
    for vote in list(votes.find({"model": {"$in": old_models}})):
        if not votes.find_one({"model": new_model, "voter": vote["voter"]}):
            votes.insert_one({k: v for k, v in vote.items() if k != "_id"} | {"model": new_model})
        votes.delete_one({"_id": vote["_id"]})
    database["shoes"].update_one({"model": new_model},
                                 {"$set": {"vote_count": votes.count_documents({"model": new_model})}})


def _needs_work(group: list, identity: dict) -> bool:
    if len(group) > 1:
        return True
    doc = group[0]
    return (doc.get("model") != identity["model"] or doc.get("brand") != identity["brand"]
            or doc.get("model_key") != identity["model_key"] or "genders" not in doc or "colorways" not in doc)


def merge_duplicate_shoes(database, dry_run: bool = False) -> dict:
    """Collapse documents that are the same shoe. Originals are copied to shoes_merge_backup first.

    Returns {"groups_merged", "docs_removed", "renamed"}. Idempotent: a clean catalog is a no-op.
    """
    from identity import identify
    shoes = database["shoes"]
    groups: dict = {}
    for doc in shoes.find({}, {"_id": 1, "model": 1, "brand": 1, "model_key": 1, "genders": 1,
                               "retailers": 1, "price_history": 1, "colorways": {"$slice": 1}}):
        ident = identify(doc.get("brand"), doc.get("model"))
        groups.setdefault(ident["model_key"], []).append((doc, ident))

    stats = {"groups_merged": 0, "docs_removed": 0, "renamed": 0}
    for entries in groups.values():
        entries.sort(key=lambda pair: (len(pair[0].get("retailers") or []), len(pair[0].get("price_history") or [])),
                     reverse=True)
        group = [doc for doc, _ in entries]
        identity = entries[0][1]
        if not _needs_work(group, identity):
            continue
        if len(group) > 1:
            stats["groups_merged"] += 1
            stats["docs_removed"] += len(group) - 1
        elif group[0].get("model") != identity["model"]:
            stats["renamed"] += 1
        if dry_run:
            continue

        full = [shoes.find_one({"_id": d["_id"]}) for d in group]
        if len(full) > 1 or full[0]["model"] != identity["model"]:
            database["shoes_merge_backup"].insert_many(
                [{**{k: v for k, v in d.items() if k != "_id"}, "original_id": d["_id"],
                  "merged_into": identity["model"], "backed_up_at": datetime.now(timezone.utc)} for d in full])
        merged = _merged_document(full, identity)
        old_models = [d["model"] for d in full if d["model"] != identity["model"]]
        shoes.delete_many({"_id": {"$in": [d["_id"] for d in full[1:]]}})
        shoes.update_one({"_id": full[0]["_id"]}, {"$set": merged, "$unset": {"gender": "", "embeddings": ""}})
        if old_models:
            _repoint_references(database, old_models, identity["model"])
    return stats


def backfill_colorways_from_backups(database) -> int:
    """Shoes merged before colorways existed: rebuild them from shoes_merge_backup."""
    shoes, backups = database["shoes"], database["shoes_merge_backup"]
    done = 0
    for doc in shoes.find({"colorways": {"$size": 0}, "merged_from.0": {"$exists": True}}, {"_id": 1, "model": 1}):
        originals = list(backups.find({"merged_into": doc["model"]}, {"_id": 0}))
        colorways = _colorways_from_docs(originals)
        if colorways:
            shoes.update_one({"_id": doc["_id"]}, {"$set": {"colorways": colorways}})
            done += 1
    return done


def classify_existing(collection) -> int:
    """Label shoes missing road/trail or gender, from their name and every alias seen."""
    from classify import normalize_category, normalize_gender
    operations = []
    query = {"$or": [{"category": None}, {"genders": {"$exists": False}}, {"genders": {"$size": 0}}]}
    for doc in collection.find(query, {"_id": 1, "model": 1, "aliases": 1, "category": 1, "genders": 1,
                                       "gender": 1, "retailers.link": 1}):
        names = [doc.get("model") or ""] + list(doc.get("aliases") or [])
        links = [r.get("link") or "" for r in doc.get("retailers") or []]
        updates = {}
        if not doc.get("category"):
            updates["category"] = normalize_category(*names, *links) or "road"
        if not doc.get("genders"):
            found = {g for g in (normalize_gender(text) for text in names + links + [doc.get("gender") or ""]) if g}
            updates["genders"] = sorted(found)
        operations.append(UpdateOne({"_id": doc["_id"]}, {"$set": updates}))
    return _flush(collection, operations)
