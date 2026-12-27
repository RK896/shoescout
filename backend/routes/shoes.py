"""Catalog read endpoints: /shoes, /shoe, /search, /brands, /deals, /stats, similar, price history."""
import logging
import re
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request

import db
import embeddings
import ttl_cache
from catalog import LIST_PROJECTION, prepare_shoe_list, prepare_shoe_response
from catalog_query import LISTED, SORTS, CatalogFilters, build_query, sort_spec
from query_parser import parse_query
from rate_limit import limiter
from vector_index import shoe_index

logger = logging.getLogger("shoescout")
router = APIRouter()

MAX_PAGE_SIZE = 100
SEMANTIC_CANDIDATES = 300
BRANDS_TTL_SECONDS = 600
STATS_TTL_SECONDS = 300


def _fetch_in_order(collection, models: list, query: Optional[dict] = None, limit: int = 0) -> list:
    """Fetch shoes by model name, keeping the given rank order."""
    if not models:
        return []
    docs = collection.find({**(query or {}), "model": {"$in": models}}, LIST_PROJECTION)
    by_model = {doc["model"]: doc for doc in docs}
    ordered = [by_model[m] for m in models if m in by_model]
    return ordered[:limit] if limit else ordered


def _word_clause(word: str) -> dict:
    pattern = {"$regex": re.escape(word), "$options": "i"}
    return {"$or": [{"model": pattern}, {"brand": pattern}]}


def _text_search(collection, query: dict, text: str, limit: int) -> list:
    """Fallback when embeddings are unavailable: all words must match, else any word."""
    words = [w for w in (text or "").split() if len(w) > 1]
    attempts = [{**query, "$and": [_word_clause(w) for w in words]}, {**query, "$or": [_word_clause(w) for w in words]}] \
        if words else [query]
    for attempt in attempts:
        docs = list(collection.find(attempt, LIST_PROJECTION).sort(sort_spec(None)).limit(limit))
        if docs:
            return docs
    return []


def known_brands() -> list:
    return [item["brand"] for item in get_brands()["brands"]]


def search_catalog(q: str, extra_filters: Optional[dict] = None, limit: int = 24) -> tuple:
    """Semantic search with structured filters. Returns (raw docs, parsed filter dict, text).

    extra_filters (same keys as /shoes params) override whatever the text implied.
    """
    collection = db.get_collection()
    parsed = parse_query(q, known_brands())
    overrides = {k: v for k, v in (extra_filters or {}).items() if v not in (None, "", False)}
    query = build_query(CatalogFilters.from_dict({**parsed.filters, **overrides}))

    vector = embeddings.encode_query_via_api(parsed.text) if parsed.text else None
    ranked = shoe_index.search(collection, vector, SEMANTIC_CANDIDATES) if vector is not None else []
    if ranked:
        return _fetch_in_order(collection, ranked, query, limit), parsed.filters, parsed.text

    docs = _text_search(collection, query, parsed.text, limit)
    return docs, parsed.filters, parsed.text


@router.get("/shoes")
def get_shoes(
    page: int = Query(1, gt=0),
    limit: int = Query(24, gt=0, le=MAX_PAGE_SIZE),
    brand: Optional[str] = Query(None, description="One brand or a comma-separated list"),
    retailer: Optional[str] = Query(None, description="One retailer or a comma-separated list"),
    gender: Optional[str] = Query(None, pattern="^(mens|womens)$"),
    category: Optional[str] = Query(None, pattern="^(road|trail)$"),
    size: Optional[str] = Query(None, max_length=10),
    width: Optional[str] = Query(None, max_length=20),
    min_price: Optional[float] = Query(None, ge=0),
    max_price: Optional[float] = Query(None, ge=0),
    min_discount: Optional[float] = Query(None, ge=0, le=100),
    all_time_low: bool = Query(False),
    color: Optional[str] = Query(None, max_length=120, description="Color buckets, comma-separated"),
    sort: str = Query("featured", pattern="^(" + "|".join(SORTS) + ")$"),
):
    """Paginated catalog; every filter and sort runs in Mongo."""
    filters = CatalogFilters.from_dict({
        "brand": brand, "retailer": retailer, "gender": gender, "category": category,
        "size": size, "width": width, "min_price": min_price, "max_price": max_price,
        "min_discount": min_discount, "all_time_low": all_time_low, "color": color,
    })
    collection = db.get_collection()
    query = build_query(filters)
    total = collection.count_documents(query)
    docs = collection.find(query, LIST_PROJECTION).sort(sort_spec(sort)).skip((page - 1) * limit).limit(limit)
    return {
        "shoes": prepare_shoe_list(docs),
        "page": page,
        "limit": limit,
        "total": total,
        "total_pages": (total + limit - 1) // limit,
    }


@router.get("/shoe")
def get_shoe(model: str = Query(..., min_length=1, max_length=200)):
    """One shoe by exact model name (for shareable shoe pages)."""
    doc = db.get_collection().find_one({"model": model}, LIST_PROJECTION)
    if not doc:
        raise HTTPException(status_code=404, detail="Shoe not found")
    colorways = (db.get_collection().find_one({"model": model}, {"_id": 0, "colorways": 1}) or {}).get("colorways") or []
    review_doc = db.get_db()["reviews"].find_one({"shoe_model": model}, {"_id": 0, "reviews.post_url": 1})
    return {**prepare_shoe_response(doc), "colorways": colorways,
            "review_count": len((review_doc or {}).get("reviews") or [])}


@router.get("/search")
@limiter.limit("60/minute")
def search_shoes(
    request: Request,
    q: str = Query("", max_length=200),
    limit: int = Query(24, ge=1, le=60),
):
    """Natural-language search: constraints become filters, the rest is ranked semantically."""
    if not q.strip():
        return {"shoes": [], "filters": {}, "text": ""}
    docs, parsed_filters, text = search_catalog(q, limit=limit)
    return {"shoes": prepare_shoe_list(docs), "filters": parsed_filters, "text": text}


def _compute_brands() -> dict:
    pipeline = [
        {"$match": {"brand": {"$nin": [None, ""]}, **LISTED}},
        {"$group": {"_id": "$brand", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    brands = [{"brand": item["_id"], "model_count": item["count"]}
              for item in db.get_collection().aggregate(pipeline)]
    return {"brands": brands, "total_brands": len(brands)}


@router.get("/brands")
def get_brands():
    return ttl_cache.cached("brands", BRANDS_TTL_SECONDS, _compute_brands)


@router.get("/deals")
def get_deals(
    min_discount: float = Query(15.0, ge=0, le=100),
    limit: int = Query(50, ge=1, le=200),
):
    """Shoes priced furthest below their typical price, best first."""
    docs = db.get_collection().find(
        build_query(CatalogFilters(min_discount=min_discount)), LIST_PROJECTION
    ).sort(sort_spec("discount")).limit(limit)
    deals = []
    for shoe in prepare_shoe_list(docs):
        deals.append({**shoe, "deal_info": {
            "retailer": shoe.get("best_retailer"),
            "current_price": shoe.get("best_price"),
            "average_price": shoe.get("typical_price"),
            "discount_percent": shoe.get("discount_pct"),
        }})
    return deals


def _compute_stats() -> dict:
    database = db.get_db()
    latest = database["scraper_runs"].find_one({"status": "success"}, {"_id": 0, "finished_at": 1},
                                                sort=[("finished_at", -1)])
    index_doc = database["site_stats"].find_one({"_id": "price_index"}, {"_id": 0}) or {}
    collection = db.get_collection()
    listed = LISTED
    return {
        "last_updated": (latest or {}).get("finished_at"),
        "shoe_count": collection.count_documents(listed),
        "deal_count": collection.count_documents({**listed, "discount_pct": {"$gte": 15}}),
        "all_time_low_count": collection.count_documents({**listed, "is_all_time_low": True}),
        "retailers": sorted(r for r in collection.distinct("retailers.retailer") if r),
        "price_index": index_doc,
    }


@router.get("/stats")
def get_stats():
    """Public site stats: freshness, catalog size, and the price index."""
    return ttl_cache.cached("stats", STATS_TTL_SECONDS, _compute_stats)


@router.get("/galaxy")
def get_galaxy():
    """Precomputed 2-D map of the catalog's embedding space (see maintenance.compute_galaxy)."""
    doc = db.get_db()["site_stats"].find_one({"_id": "galaxy"}, {"_id": 0})
    return doc or {"points": []}


@router.get("/shoes/{shoe_model:path}/price-history")
def get_price_history(shoe_model: str):
    shoe = db.get_collection().find_one({"model": shoe_model}, {"_id": 0, "price_history": 1})
    if not shoe:
        raise HTTPException(status_code=404, detail="Shoe not found")
    history = sorted(shoe.get("price_history") or [], key=lambda e: str(e.get("timestamp", "")), reverse=True)
    return {"model": shoe_model, "history": history}


@router.get("/shoes/{shoe_model:path}/similar")
def get_similar_shoes(shoe_model: str, limit: int = Query(5, ge=1, le=20)):
    collection = db.get_collection()
    target = collection.find_one({"model": shoe_model}, {"_id": 0, "brand": 1})
    if not target:
        raise HTTPException(status_code=404, detail="Shoe not found")

    vector = shoe_index.vector_for(collection, shoe_model)
    ranked = shoe_index.search(collection, vector, limit * 3, exclude={shoe_model}) if vector is not None else []
    docs = _fetch_in_order(collection, ranked, LISTED, limit)
    if not docs:
        docs = list(collection.find(
            {"brand": target.get("brand"), "model": {"$ne": shoe_model}, **LISTED},
            LIST_PROJECTION,
        ).limit(limit))
    return prepare_shoe_list(docs)
