"""POST /chat: the tool-using shoe-finder agent."""
import os
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

import chat
import db
from catalog import LIST_PROJECTION, prepare_shoe_list, prepare_shoe_response
from catalog_query import LISTED
from rate_limit import limiter
from routes.reviews import reviews_for_shoe
from routes.shoes import search_catalog

router = APIRouter()

MAX_CHAT_MESSAGE_LEN = 500
MAX_HISTORY_ITEM_LEN = 2000
CHAT_DAILY_LIMIT = int(os.getenv("CHAT_DAILY_LIMIT", "1000"))
BUDGET_REACHED = "The shoe finder has hit its daily limit. Please try again tomorrow, or use the search bar above."


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., max_length=MAX_HISTORY_ITEM_LEN)


class ChatRequest(BaseModel):
    message: str = Field(..., max_length=MAX_CHAT_MESSAGE_LEN)
    history: list[ChatTurn] = Field(default_factory=list, max_length=chat.MAX_HISTORY_TURNS)


def _search(query: str, filters: dict) -> list:
    docs, _, _ = search_catalog(query, filters, limit=8)
    return prepare_shoe_list(docs)


def _get_shoe(model: str):
    doc = db.get_collection().find_one({"model": model}, LIST_PROJECTION)
    return prepare_shoe_response(doc) if doc else None


def _get_deals(min_discount: float) -> list:
    docs = db.get_collection().find(
        {**LISTED, "discount_pct": {"$gte": min_discount}}, LIST_PROJECTION
    ).sort([("discount_pct", -1)]).limit(8)
    return prepare_shoe_list(docs)


def build_toolbox() -> chat.ToolBox:
    return chat.ToolBox(search=_search, get_shoe=_get_shoe,
                        get_reviews=lambda model: reviews_for_shoe(model, 6), get_deals=_get_deals)


def _within_daily_budget() -> bool:
    """Global cost ceiling: count chats per UTC day in Mongo (shared across workers)."""
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    doc = db.get_db()["usage"].find_one_and_update(
        {"_id": f"chat:{day}"}, {"$inc": {"count": 1}}, upsert=True, return_document=True,
    )
    return (doc or {}).get("count", 0) <= CHAT_DAILY_LIMIT


@router.post("/chat")
@limiter.limit("10/minute")
def chat_endpoint(request: Request, body: ChatRequest):
    message = body.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message is required")
    if not _within_daily_budget():
        return {"response": BUDGET_REACHED, "shoes": []}
    history = [turn.model_dump() for turn in body.history]
    return chat.run_agent(message, history, build_toolbox())
