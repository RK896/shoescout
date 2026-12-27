"""
Build Mongo queries for the catalog from filter values.

Shared by /shoes, /search, and the chat agent's search tool so every surface
filters the same way. Relies on fields stored by maintenance.refresh_derived_fields.
"""
import re
from dataclasses import dataclass
from typing import Optional

from catalog import normalize_size, normalize_width

SORTS = {
    "featured": [("retailer_count", -1), ("discount_pct", -1), ("model", 1)],
    "price_asc": [("best_price", 1), ("model", 1)],
    "price_desc": [("best_price", -1), ("model", 1)],
    "discount": [("discount_pct", -1), ("best_price", 1)],
    "name": [("brand", 1), ("model", 1)],
}
DEFAULT_SORT = "featured"
_GENDERS = {"mens": ["Men", "Unisex"], "womens": ["Women", "Unisex"]}


# A shoe is shown when it has at least one live listing and isn't hidden (accessories, merged-away docs).
LISTED = {"retailers.0": {"$exists": True}, "hidden": {"$ne": True}}


def split_list(value: Optional[str]) -> list:
    return [part.strip() for part in (value or "").split(",") if part.strip()]


@dataclass(frozen=True)
class CatalogFilters:
    brands: tuple = ()
    retailers: tuple = ()
    gender: Optional[str] = None
    category: Optional[str] = None
    size: Optional[str] = None
    width: Optional[str] = None
    min_price: Optional[float] = None
    max_price: Optional[float] = None
    min_discount: Optional[float] = None
    all_time_low: bool = False
    colors: tuple = ()

    @classmethod
    def from_dict(cls, values: dict) -> "CatalogFilters":
        brand = values.get("brand")
        return cls(
            brands=tuple(split_list(brand) if isinstance(brand, str) else brand or ()),
            retailers=tuple(split_list(values.get("retailer"))),
            gender=values.get("gender"),
            category=values.get("category"),
            size=values.get("size"),
            width=values.get("width"),
            min_price=values.get("min_price"),
            max_price=values.get("max_price"),
            min_discount=values.get("min_discount"),
            all_time_low=bool(values.get("all_time_low")),
            colors=tuple(c.lower() for c in split_list(values.get("color"))),
        )


def _exact_ci(values) -> dict:
    """Case-insensitive exact match on any of the values."""
    pattern = "^(?:" + "|".join(re.escape(v) for v in values) + ")$"
    return {"$regex": pattern, "$options": "i"}


def build_query(filters: CatalogFilters) -> dict:
    query: dict = dict(LISTED)
    if filters.brands:
        query["brand"] = _exact_ci(filters.brands)
    if filters.retailers:
        query["retailers.retailer"] = _exact_ci(filters.retailers)
    if filters.category:
        query["category"] = filters.category.lower()
    genders = _GENDERS.get((filters.gender or "").lower())
    if genders:
        query["genders"] = {"$in": genders}
    if filters.size:
        size = normalize_size(filters.size)
        prefix = {"mens": "m", "womens": "w"}.get((filters.gender or "").lower())
        # With a gender chosen, a men's 10 must not match a women's 10.
        query["size_keys"] = {"$in": [f"{prefix}:{size}", f"u:{size}", f"?:{size}"]} if prefix else size
    if filters.width:
        query["width_keys"] = normalize_width(filters.width)

    price: dict = {}
    if filters.min_price is not None:
        price["$gte"] = filters.min_price
    if filters.max_price is not None:
        price["$lte"] = filters.max_price
    if price:
        query["best_price"] = price
    if filters.min_discount is not None:
        query["discount_pct"] = {"$gte": filters.min_discount}
    if filters.all_time_low:
        query["is_all_time_low"] = True
    if filters.colors:
        query["color_keys"] = {"$in": list(filters.colors)}
    return query


def sort_spec(sort: Optional[str]) -> list:
    return SORTS.get(sort or DEFAULT_SORT, SORTS[DEFAULT_SORT])
