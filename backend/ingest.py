"""
Shared ingestion logic: writes scraped shoes into MongoDB.

Used by both the GitHub Actions runner (scrape_runner.py) and the admin
/scrape endpoint (main.py), so the two paths can never drift apart again.

Rules:
- The latest scraped price for a retailer always replaces the stored one
  (sale prices must expire). Duplicates of the same model+retailer inside a
  single batch collapse to the lowest price first.
- Every write appends a capped price_history snapshot.
- gender/category are normalized or inferred (classify.py), stored on insert
  and backfilled on existing docs that lack them.
"""
import re
from datetime import datetime, timezone
from typing import Optional

from classify import classify, is_shoe
from identity import identify

MAX_PRICE_HISTORY = 2000
_PRICE_PATTERN = re.compile(r"\d+\.?\d*")
_TRUTHY_STRINGS = {"1", "true", "yes", "y", "available", "in_stock"}
_BACKFILL_FIELDS = ("category",)


def parse_price(price_str) -> float:
    """Parse a price string like '$1,299.99' to float. Returns inf on failure."""
    if not price_str:
        return float("inf")
    match = _PRICE_PATTERN.search(str(price_str).replace(",", ""))
    return float(match.group()) if match else float("inf")


# ---------------------------------------------------------------------------
# Size variants
# ---------------------------------------------------------------------------

def _coerce_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in _TRUTHY_STRINGS
    return bool(value)


def _normalize_variant_entry(raw_variant) -> Optional[dict]:
    if not isinstance(raw_variant, dict):
        return None
    size = str(raw_variant.get("size", "")).strip()
    if not size:
        return None
    return {
        "size": size,
        "width": str(raw_variant.get("width", "")).strip(),
        "price": raw_variant.get("price", ""),
        "list_price": raw_variant.get("list_price", ""),
        "available": _coerce_bool(raw_variant.get("available", False)),
        "variant_id": str(raw_variant.get("variant_id", "")).strip(),
        "link": str(raw_variant.get("link", "")).strip(),
        "gender": raw_variant.get("gender") or None,
    }


def _variant_identity_key(variant: dict) -> tuple:
    if variant.get("variant_id"):
        return ("id", variant["variant_id"])
    return ("variant", variant["size"].lower(), variant["width"].lower(), variant["link"], variant.get("gender"))


def _merge_variant_entries(existing_variants, incoming_variants) -> list:
    """Merge variants by identity; incoming data wins, missing fields fall back to stored ones."""
    merged: dict = {}
    for raw_variant in list(existing_variants or []) + list(incoming_variants or []):
        normalized = _normalize_variant_entry(raw_variant)
        if not normalized:
            continue
        key = _variant_identity_key(normalized)
        previous = merged.get(key, {})
        merged[key] = {
            **normalized,
            "width": normalized["width"] or previous.get("width", ""),
            "link": normalized["link"] or previous.get("link", ""),
        }
    return list(merged.values())


def _build_variant_metadata(incoming_shoe: dict, existing_shoe: Optional[dict] = None) -> dict:
    incoming_variants = incoming_shoe.get("size_variants") or incoming_shoe.get("variants") or []
    if not incoming_variants:
        return {}
    gender = incoming_shoe.get("gender")
    incoming_variants = [{**v, "gender": v.get("gender") or gender} if isinstance(v, dict) else v
                         for v in incoming_variants]
    existing_variants = []
    if existing_shoe:
        existing_variants = existing_shoe.get("size_variants") or existing_shoe.get("variants") or []

    merged = _merge_variant_entries(existing_variants, incoming_variants)
    available = [v for v in merged if v["available"]]
    return {
        "size_variants": merged,
        "available_sizes": sorted({v["size"] for v in available}),
        "available_widths": sorted({v["width"] for v in available if v["width"]}),
    }


# ---------------------------------------------------------------------------
# Batch handling
# ---------------------------------------------------------------------------

def dedupe_batch(shoes) -> list:
    """Keep one entry per (model, retailer): the lowest price seen in this batch."""
    best: dict = {}
    for shoe in shoes:
        model = (shoe.get("model") or "").strip()
        if not model:
            continue
        key = (model, shoe.get("retailer", ""))
        current = best.get(key)
        if current is None or parse_price(shoe.get("price")) < parse_price(current.get("price")):
            best[key] = {**shoe, "model": model}
    return list(best.values())


def _price_history_push(retailer: str, price, timestamp: datetime) -> dict:
    price_value = parse_price(price)
    snapshot = {
        "retailer": retailer,
        "price": price,
        "price_value": price_value if price_value != float("inf") else None,
        "timestamp": timestamp,
    }
    return {"price_history": {"$each": [snapshot], "$slice": -MAX_PRICE_HISTORY}}


def _find_retailer(existing_shoe: dict, retailer: str) -> Optional[dict]:
    for entry in existing_shoe.get("retailers", []):
        if entry.get("retailer") == retailer:
            return entry
    return None


def _backfill_fields(shoe: dict, existing_shoe: dict) -> dict:
    return {
        field: shoe[field]
        for field in _BACKFILL_FIELDS
        if shoe.get(field) and not existing_shoe.get(field)
    }


def _identity_ops(shoe: dict) -> dict:
    """$addToSet for fields that accumulate across colorways/listings."""
    ops = {"aliases": shoe.get("raw_model") or shoe["model"]}
    if shoe.get("gender"):
        ops["genders"] = shoe["gender"]
    return ops


def _build_update(shoe: dict, existing_shoe: Optional[dict], timestamp: datetime) -> tuple:
    """Return (query, update, upsert) for one deduped shoe."""
    model, retailer = shoe["model"], shoe.get("retailer", "")
    price, link = shoe.get("price", ""), shoe.get("link", "")
    variant_metadata = _build_variant_metadata(shoe, existing_shoe)
    retailer_entry = {"retailer": retailer, "price": price, "link": link, "last_seen": timestamp}
    push = _price_history_push(retailer, price, timestamp)
    add_to_set = _identity_ops(shoe)

    if existing_shoe is None:
        set_fields = {
            "brand": shoe.get("brand", ""),
            "model": model,
            "model_key": shoe.get("model_key"),
            "image": shoe.get("image"),
            "category": shoe.get("category"),
            **variant_metadata,
        }
        update = {"$set": set_fields, "$addToSet": {**add_to_set, "retailers": retailer_entry}, "$push": push}
        return {"model": model}, update, True

    set_fields = {**variant_metadata, **_backfill_fields(shoe, existing_shoe)}
    if shoe.get("model_key") and not existing_shoe.get("model_key"):
        set_fields["model_key"] = shoe["model_key"]
    if _find_retailer(existing_shoe, retailer) is not None:
        set_fields = {
            **set_fields,
            "retailers.$.price": price,
            "retailers.$.link": link,
            "retailers.$.last_seen": timestamp,
        }
        update = {"$set": set_fields, "$push": push, "$addToSet": add_to_set}
        return {"model": model, "retailers.retailer": retailer}, update, False

    update = {"$addToSet": {**add_to_set, "retailers": retailer_entry}, "$push": push}
    if set_fields:
        update = {**update, "$set": set_fields}
    return {"model": model}, update, False


def canonicalize(shoe: dict) -> dict:
    """Listing with canonical brand/display model/merge key; the raw name is kept as an alias."""
    ident = identify(shoe.get("brand"), shoe.get("model"))
    explicit = (shoe.get("colorway") or "").strip()
    raw = (shoe.get("model") or "").strip()
    return {**shoe, **ident, "colorway": explicit or ident["colorway"],
            "raw_model": f"{raw} {explicit}".strip() if explicit else raw}


def _find_existing(collection, shoe: dict) -> Optional[dict]:
    return collection.find_one({"model_key": shoe["model_key"]}) or collection.find_one({"model": shoe["model"]})


def add_shoes_to_db(shoes, collection, timestamp: Optional[datetime] = None) -> int:
    """Upsert scraped shoes into the shoes collection. Returns the number written.

    Colorways and naming variants of one shoe collapse into one document (identity.py);
    per retailer the cheapest listing in the batch wins.
    """
    timestamp = timestamp or datetime.now(timezone.utc)
    listings = [canonicalize(classify(s)) for s in shoes if (s.get("model") or "").strip() and is_shoe(s)]
    written = 0
    colorway_entries: dict = {}
    for listing in listings:
        from colorways import entry_from_listing
        entry = entry_from_listing(listing, timestamp)
        if entry:
            colorway_entries.setdefault(listing["model_key"], []).append(entry)
    for shoe in dedupe_batch(listings):
        existing_shoe = _find_existing(collection, shoe)
        if existing_shoe is not None:
            shoe = {**shoe, "model": existing_shoe["model"]}
        query, update, upsert = _build_update(shoe, existing_shoe, timestamp)
        if upsert:
            collection.update_one(query, update, upsert=True)
        else:
            collection.update_one(query, update)
        written += 1
    _store_colorways(collection, colorway_entries)
    return written


def _store_colorways(collection, entries_by_key: dict) -> None:
    from colorways import merge_colorways
    for key, entries in entries_by_key.items():
        doc = collection.find_one({"model_key": key}, {"_id": 1, "colorways": 1})
        if doc:
            collection.update_one({"_id": doc["_id"]},
                                  {"$set": {"colorways": merge_colorways(doc.get("colorways"), entries)}})
