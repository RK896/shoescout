"""
Colorways of one shoe: name, color buckets, image and the cheapest listing seen.

Retailers list each colorway separately; identity.py folds them into one shoe and
this module keeps what made them different, so the site can filter by color and
show "the black one is $20 cheaper at Zappos".
"""
from datetime import datetime
from typing import Optional

from identity import color_buckets
from ingest import parse_price

MAX_COLORWAYS = 40


def entry_from_listing(listing: dict, timestamp: Optional[datetime] = None) -> Optional[dict]:
    """Colorway entry for a canonicalized listing; None when the listing names no colorway."""
    name = (listing.get("colorway") or "").strip()
    if not name:
        return None
    price = parse_price(listing.get("price"))
    return {
        "name": name,
        "colors": color_buckets(name),
        "image": listing.get("image"),
        "retailer": listing.get("retailer"),
        "price": listing.get("price"),
        "price_value": None if price == float("inf") else price,
        "link": listing.get("link"),
        "last_seen": timestamp,
    }


def _price(entry: dict) -> float:
    value = entry.get("price_value")
    return value if isinstance(value, (int, float)) else float("inf")


def merge_colorways(existing: list, incoming: list) -> list:
    """One entry per colorway name: the cheapest listing wins, the image is kept if the winner lacks one."""
    merged: dict = {}
    for entry in list(existing or []) + list(incoming or []):
        key = entry["name"].lower()
        current = merged.get(key)
        if current is None or _price(entry) < _price(current):
            merged[key] = {**entry, "image": entry.get("image") or (current or {}).get("image")}
    return sorted(merged.values(), key=_price)[:MAX_COLORWAYS]


def color_keys(colorways: list) -> list:
    from identity import COLOR_ORDER
    found = {c for entry in colorways or [] for c in entry.get("colors") or []}
    return [c for c in COLOR_ORDER if c in found]
