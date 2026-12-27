"""Deal Hunter endpoints: create (double opt-in), preview, confirm, stop."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, EmailStr, Field

import alerts
import db
import hunts
import mailer
from catalog import prepare_shoe_list
from query_parser import parse_query
from rate_limit import limiter
from routes.alerts_api import is_verified, mark_verified
from routes.pages import page
from routes.shoes import known_brands, search_catalog

router = APIRouter()

MAX_BRIEF_LEN = 400
PREVIEW_LIMIT = 4


class HuntRequest(BaseModel):
    email: EmailStr
    brief: str = Field(..., min_length=3, max_length=MAX_BRIEF_LEN)


class HuntPreviewRequest(BaseModel):
    brief: str = Field(..., min_length=3, max_length=MAX_BRIEF_LEN)


def _parse(brief: str):
    return parse_query(brief, known_brands())


def _preview(brief: str) -> dict:
    parsed = _parse(brief)
    docs, _, _ = search_catalog(brief, limit=PREVIEW_LIMIT)
    return {"filters": parsed.filters, "text": parsed.text, "matches_now": prepare_shoe_list(docs)}


@router.post("/hunts/preview")
@limiter.limit("20/minute")
def preview_hunt(request: Request, body: HuntPreviewRequest):
    """What the hunter understood, and what already matches today."""
    return _preview(body.brief.strip())


@router.post("/hunts", dependencies=[Depends(mailer.require_email_features)])
@limiter.limit("5/minute")
def create_hunt(request: Request, body: HuntRequest):
    email, brief = str(body.email).strip().lower(), body.brief.strip()
    coll = db.get_db()["hunts"]
    if coll.count_documents({"email": email, "status": {"$in": ["pending", "active"]}}) >= hunts.MAX_HUNTS_PER_EMAIL:
        raise HTTPException(status_code=429, detail="That email already has the maximum number of hunts.")

    parsed = _parse(brief)
    verified = is_verified(email)
    now = datetime.now(timezone.utc)
    doc = {
        "email": email, "brief": brief, "filters": parsed.filters, "text": parsed.text,
        "created_at": now, "expires_at": hunts.hunt_expiry(now), "last_sent_at": None, "sent": {},
        "active": verified, "status": "active" if verified else "pending",
        "confirm_token": None if verified else alerts.new_token(), "token": alerts.new_token(),
    }
    coll.insert_one(doc)
    if not verified:
        mailer.send(hunts.build_hunt_confirmation(email, brief, doc["confirm_token"]), email)
    return {
        "status": doc["status"],
        "message": "Hunting! We'll email you when something fits." if verified
        else "Check your inbox to start the hunt.",
        "filters": parsed.filters,
        "text": parsed.text,
    }


@router.get("/hunts/confirm", response_class=HTMLResponse)
def confirm_hunt(token: str = Query(..., min_length=10, max_length=100)):
    coll = db.get_db()["hunts"]
    hunt = coll.find_one({"confirm_token": token})
    if not hunt:
        return page(404, "Link expired", "This link isn't valid anymore. Start the hunt again from the site.")
    coll.update_one({"_id": hunt["_id"]}, {"$set": {"active": True, "status": "active", "confirm_token": None}})
    mark_verified(hunt["email"])
    return page(200, "The hunt is on", "We'll check every price update and email you when something fits your brief.")


@router.get("/hunts/stop", response_class=HTMLResponse)
def stop_hunt(token: str = Query(..., min_length=10, max_length=100)):
    result = db.get_db()["hunts"].update_one({"token": token}, {"$set": {"active": False, "status": "cancelled"}})
    if result.matched_count == 0:
        return page(404, "Hunt not found", "This hunt may already have been stopped.")
    return page(200, "Hunt stopped", "You won't get any more emails for this hunt.")
