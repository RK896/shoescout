"""Read-only review endpoints. Enrichment happens in the weekly job (enrich_reviews.py)."""
from typing import Optional

from fastapi import APIRouter, Query, Request

import db
from rate_limit import limiter

router = APIRouter()

DEFAULT_REVIEW_LIMIT = 20
MAX_REVIEW_LIMIT = 50
_PUBLIC_REVIEW_FIELDS = ("post_title", "post_url", "post_score", "post_created_utc", "summary",
                         "pros", "cons", "sentiment", "miles_reported", "fit")


def _public(review: dict) -> dict:
    return {field: review.get(field) for field in _PUBLIC_REVIEW_FIELDS if field in review}


def reviews_for_shoe(shoe_model: str, limit: int = DEFAULT_REVIEW_LIMIT) -> list:
    doc = db.get_db()["reviews"].find_one({"shoe_model": shoe_model}, {"_id": 0, "reviews": 1})
    reviews = sorted((doc or {}).get("reviews") or [], key=lambda r: r.get("post_score") or 0, reverse=True)
    return [_public(r) for r in reviews[:limit]]


@router.get("/reviews")
@limiter.limit("60/minute")
def get_reviews(
    request: Request,
    shoe_model: Optional[str] = Query(None, max_length=200),
    limit: int = Query(DEFAULT_REVIEW_LIMIT, ge=1, le=MAX_REVIEW_LIMIT),
):
    """Reviews for one shoe (best first). Without shoe_model: which shoes have reviews."""
    if shoe_model is not None:
        return reviews_for_shoe(shoe_model, limit)
    pipeline = [
        {"$project": {"_id": 0, "shoe_model": 1, "review_count": {"$size": {"$ifNull": ["$reviews", []]}}}},
        {"$sort": {"review_count": -1}},
        {"$limit": MAX_REVIEW_LIMIT},
    ]
    return list(db.get_db()["reviews"].aggregate(pipeline))
