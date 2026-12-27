"""Community votes: "which shoes do runners love right now?"

One vote per shoe per visitor. A visitor is an HMAC of their IP with a server
secret, so raw IPs are never stored and the hash can't be reversed without the
secret. Shoe docs carry a denormalized vote_count for cheap sorting.
"""
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

import db
from catalog import LIST_PROJECTION, prepare_shoe_list
from catalog_query import LISTED
from rate_limit import client_ip, limiter

router = APIRouter()

TRENDING_DAYS = 7
MAX_LEADERBOARD = 60


def _secret() -> bytes:
    return (os.getenv("VOTE_SALT") or os.getenv("ADMIN_KEY") or "runningshoedeals-votes").encode()


def voter_id(request: Request) -> str:
    return hmac.new(_secret(), client_ip(request).encode(), hashlib.sha256).hexdigest()[:32]


class VoteRequest(BaseModel):
    model: str = Field(..., min_length=1, max_length=200)


def _votes():
    return db.get_db()["votes"]


def _count(model: str) -> int:
    doc = db.get_collection().find_one({"model": model}, {"vote_count": 1})
    return (doc or {}).get("vote_count", 0)


@router.post("/votes")
@limiter.limit("30/minute")
def cast_vote(request: Request, body: VoteRequest):
    model = body.model.strip()
    if not db.get_collection().find_one({"model": model, **LISTED}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Shoe not found")
    try:
        _votes().insert_one({"model": model, "voter": voter_id(request), "created_at": datetime.now(timezone.utc)})
    except DuplicateKeyError:
        return {"model": model, "voted": True, "vote_count": _count(model), "message": "Already voted"}
    db.get_collection().update_one({"model": model}, {"$inc": {"vote_count": 1}})
    return {"model": model, "voted": True, "vote_count": _count(model)}


@router.delete("/votes")
@limiter.limit("30/minute")
def remove_vote(request: Request, model: str = Query(..., min_length=1, max_length=200)):
    result = _votes().delete_one({"model": model, "voter": voter_id(request)})
    if result.deleted_count:
        db.get_collection().update_one({"model": model, "vote_count": {"$gt": 0}}, {"$inc": {"vote_count": -1}})
    return {"model": model, "voted": False, "vote_count": _count(model)}


def _trending_counts(since: datetime) -> dict:
    pipeline = [
        {"$match": {"created_at": {"$gte": since}}},
        {"$group": {"_id": "$model", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": MAX_LEADERBOARD},
    ]
    return {row["_id"]: row["count"] for row in _votes().aggregate(pipeline)}


@router.get("/popular")
def popular(period: str = Query("all", pattern="^(all|week)$"), limit: int = Query(30, ge=1, le=MAX_LEADERBOARD)):
    """Leaderboard: all-time by vote_count, or this week's most-voted."""
    collection = db.get_collection()
    trending = _trending_counts(datetime.now(timezone.utc) - timedelta(days=TRENDING_DAYS))
    if period == "week":
        models = list(trending)[:limit]
        docs = {d["model"]: d for d in collection.find({"model": {"$in": models}, **LISTED}, LIST_PROJECTION)}
        ordered = [docs[m] for m in models if m in docs]
    else:
        ordered = list(collection.find({**LISTED, "vote_count": {"$gt": 0}}, LIST_PROJECTION)
                       .sort([("vote_count", -1), ("model", 1)]).limit(limit))
    shoes = prepare_shoe_list(ordered)
    return {"period": period, "shoes": [{**s, "votes_7d": trending.get(s["model"], 0)} for s in shoes]}
