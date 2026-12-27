"""Price-alert endpoints: create (double opt-in), confirm, unsubscribe."""
import logging
from datetime import datetime, timezone
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, EmailStr, Field

import alerts
import db
import mailer
from catalog import current_best
from rate_limit import limiter
from routes.pages import page

logger = logging.getLogger("shoescout")
router = APIRouter()

MAX_TARGET_PRICE = 2000


class AlertCreateRequest(BaseModel):
    email: EmailStr
    shoe_model: str = Field(..., min_length=1, max_length=200)
    target_price: float = Field(..., gt=0, le=MAX_TARGET_PRICE)


def _alerts_collection():
    return db.get_db()["alerts"]


def is_verified(email: str) -> bool:
    return db.get_db()["subscribers"].find_one({"email": email, "verified_at": {"$ne": None}}) is not None


def mark_verified(email: str) -> None:
    db.get_db()["subscribers"].update_one(
        {"email": email}, {"$set": {"verified_at": datetime.now(timezone.utc)}}, upsert=True
    )


@router.post("/alerts", dependencies=[Depends(mailer.require_email_features)])
@limiter.limit("10/minute")
def create_alert(request: Request, body: AlertCreateRequest):
    """Watch a shoe. New emails confirm by link first; verified emails go live immediately."""
    email = str(body.email).strip().lower()
    shoe_model = body.shoe_model.strip()
    target_price = round(body.target_price, 2)

    shoe = db.get_collection().find_one({"model": shoe_model}, {"_id": 0, "brand": 1, "image": 1, "retailers": 1})
    if not shoe:
        raise HTTPException(status_code=404, detail="Shoe not found.")
    current_price, _, _ = current_best(shoe.get("retailers"))
    coll = _alerts_collection()
    result = {"email": email, "shoe_model": shoe_model, "target_price": target_price, "current_price": current_price}

    existing = coll.find_one({"email": email, "shoe_model": shoe_model, "status": {"$in": ["pending", "active"]}})
    if existing:
        coll.update_one({"_id": existing["_id"]}, {"$set": {"target_price": target_price}})
        status = existing.get("status", "active")
        return {**result, "status": status, "message": "Alert updated."}

    live_count = coll.count_documents({"email": email, "status": {"$in": ["pending", "active"]}})
    if live_count >= alerts.MAX_ACTIVE_ALERTS_PER_EMAIL:
        raise HTTPException(status_code=429, detail="That email already has the maximum number of alerts.")

    verified = is_verified(email)
    doc = {
        "email": email, "shoe_model": shoe_model, "shoe_brand": shoe.get("brand", ""),
        "shoe_image": shoe.get("image", ""), "target_price": target_price, "current_price": current_price,
        "created_at": datetime.now(timezone.utc), "last_triggered": None,
        "active": verified, "status": "active" if verified else "pending",
        "confirm_token": None if verified else alerts.new_token(),
        "unsubscribe_token": alerts.new_token(),
    }
    coll.insert_one(doc)
    if verified:
        return {**result, "status": "active", "message": "Alert set. We'll email you when it drops."}

    if not alerts.send_confirmation_email(email, shoe_model, target_price, doc["confirm_token"]):
        logger.warning("Confirmation email not sent for new alert")
    return {**result, "status": "pending", "message": "Check your inbox to confirm the alert."}


@router.get("/alerts/confirm", response_class=HTMLResponse)
def confirm_alert(token: str = Query(..., min_length=10, max_length=100)):
    coll = _alerts_collection()
    alert = coll.find_one({"confirm_token": token})
    if not alert:
        return page(404, "Link expired", "This confirmation link isn't valid anymore. Set the alert again from the site.")
    coll.update_one({"_id": alert["_id"]}, {"$set": {"active": True, "status": "active", "confirm_token": None}})
    mark_verified(alert["email"])
    return page(200, "You're all set", f"We'll email you when {alert.get('shoe_model', 'this shoe')} hits your price.")


def _alert_filter(token: Optional[str], legacy_id: Optional[str]) -> Optional[dict]:
    if token:
        return {"unsubscribe_token": token}
    if legacy_id and ObjectId.is_valid(legacy_id):
        return {"_id": ObjectId(legacy_id)}
    return None


@router.get("/alerts/unsubscribe", response_class=HTMLResponse)
def unsubscribe_alert(
    token: Optional[str] = Query(None, max_length=100),
    id: Optional[str] = Query(None, max_length=40, description="Legacy links from older emails"),
):
    query = _alert_filter(token, id)
    if query is None:
        return page(400, "Invalid link", "This unsubscribe link is malformed.")
    try:
        result = _alerts_collection().update_one(query, {"$set": {"active": False, "status": "cancelled"}})
    except Exception:
        logger.exception("Unsubscribe failed")
        return page(500, "Something went wrong", "Please try the link again in a minute.")
    if result.matched_count == 0:
        return page(404, "Alert not found", "This alert may already have been removed.")
    return page(200, "Unsubscribed", "You won't get any more emails for this price alert.")
