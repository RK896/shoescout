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

from classify import classify

MAX_PRICE_HISTORY = 2000
_PRICE_PATTERN = re.compile(r"\d+\.?\d*")
_TRUTHY_STRINGS = {"1", "true", "yes", "y", "available", "in_stock"}
_BACKFILL_FIELDS = ("gender", "category")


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
    }


def _variant_identity_key(variant: dict) -> tuple:
    if variant.get("variant_id"):
        return ("id", variant["variant_id"])
    return ("variant", variant["size"].lower(), variant["width"].lower(), variant["link"])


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


def _build_update(shoe: dict, existing_shoe: Optional[dict], timestamp: datetime) -> tuple:
    """Return (query, update, upsert) for one deduped shoe."""
    model, retailer = shoe["model"], shoe.get("retailer", "")
    price, link = shoe.get("price", ""), shoe.get("link", "")
    variant_metadata = _build_variant_metadata(shoe, existing_shoe)
    retailer_entry = {"retailer": retailer, "price": price, "link": link, "last_seen": timestamp}
    push = _price_history_push(retailer, price, timestamp)

    if existing_shoe is None:
        set_fields = {
            "brand": shoe.get("brand", ""),
            "model": model,
            "image": shoe.get("image"),
            "gender": shoe.get("gender"),
            "category": shoe.get("category"),
            **variant_metadata,
        }
        update = {"$set": set_fields, "$addToSet": {"retailers": retailer_entry}, "$push": push}
        return {"model": model}, update, True

    set_fields = {**variant_metadata, **_backfill_fields(shoe, existing_shoe)}
    if _find_retailer(existing_shoe, retailer) is not None:
        set_fields = {
            **set_fields,
            "retailers.$.price": price,
            "retailers.$.link": link,
            "retailers.$.last_seen": timestamp,
        }
        return {"model": model, "retailers.retailer": retailer}, {"$set": set_fields, "$push": push}, False

    update = {"$addToSet": {"retailers": retailer_entry}, "$push": push}
    if set_fields:
        update = {**update, "$set": set_fields}
    return {"model": model}, update, False


def add_shoes_to_db(shoes, collection, timestamp: Optional[datetime] = None) -> int:
    """Upsert scraped shoes into the shoes collection. Returns the number written."""
    timestamp = timestamp or datetime.now(timezone.utc)
    written = 0
    for shoe in dedupe_batch([classify(s) for s in shoes]):
        existing_shoe = collection.find_one({"model": shoe["model"]})
        query, update, upsert = _build_update(shoe, existing_shoe, timestamp)
        if upsert:
            collection.update_one(query, update, upsert=True)
        else:
            collection.update_one(query, update)
        written += 1
    return written
