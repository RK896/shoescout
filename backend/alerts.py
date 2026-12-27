"""
Price alerts: double opt-in subscriptions and the post-scrape checker.

alerts collection:
    email, shoe_model, shoe_brand, shoe_image, target_price, current_price,
    created_at, last_triggered, active (bool: only confirmed alerts fire),
    status ("pending" | "active" | "cancelled"), confirm_token, unsubscribe_token

subscribers collection: {email, verified_at}. An email that has confirmed once
gets later alerts activated immediately (each email still has unsubscribe).
"""
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import mailer
from catalog import current_best
from mailer import API_URL, SITE_URL, esc  # noqa: F401  (re-exported for callers/tests)

logger = logging.getLogger("shoescout")

COOLDOWN = timedelta(hours=24)
MAX_ACTIVE_ALERTS_PER_EMAIL = 25


def new_token() -> str:
    return secrets.token_urlsafe(24)


def unsubscribe_url(alert: dict) -> str:
    token = alert.get("unsubscribe_token")
    if token:
        return f"{API_URL}/alerts/unsubscribe?token={token}"
    return f"{API_URL}/alerts/unsubscribe?id={alert['_id']}"


# ─────────────────────────────────────────────────────────────────────────────
# Emails
# ─────────────────────────────────────────────────────────────────────────────

def build_confirmation_email(email: str, shoe_model: str, target_price: float, confirm_token: str):
    confirm = f"{API_URL}/alerts/confirm?token={confirm_token}"
    inner = (
        f'<h1 style="font:600 24px {mailer.FONT};margin:6px 0 10px">Confirm your price alert</h1>'
        f"<p>We'll email you when <strong>{esc(shoe_model)}</strong> drops to "
        f"<strong>${target_price:.2f}</strong> or less.</p>"
        f'<p style="margin:22px 0">{mailer.button(confirm, "Yes, watch this shoe")}</p>'
        f'<p style="color:{mailer.MUTED};font-size:13px">Didn\'t ask for this? Ignore this email and nothing happens.</p>'
    )
    html = mailer.layout("Confirm your price alert", inner, "You only get alerts you confirm.")
    plain = (f"Confirm your runningshoedeals.fyi price alert for {shoe_model} at ${target_price:.2f}:\n"
             f"{confirm}\n\nDidn't ask for this? Ignore this email.")
    return mailer.build_message(email, f"Confirm your alert: {shoe_model}", html, plain)


def _build_alert_email(email, shoe_model, shoe_brand, shoe_image, target_price, current_price,
                       retailer, buy_link, alert_id, unsubscribe: Optional[str] = None):
    """Rich HTML alert email. Scraped values are escaped before interpolation."""
    unsubscribe = unsubscribe or f"{API_URL}/alerts/unsubscribe?id={alert_id}"
    image = (f'<img src="{esc(shoe_image)}" width="140" alt="{esc(shoe_model)}" '
             f'style="display:block;margin:6px 0 14px;mix-blend-mode:multiply">') if shoe_image else ""
    inner = (
        f'<p style="margin:0;color:{mailer.MOSS};font-weight:700;letter-spacing:.06em;font-size:12px">PRICE DROP</p>'
        f'<h1 style="font:600 24px {mailer.FONT};margin:4px 0 2px">{esc(shoe_model)}</h1>'
        f'<p style="margin:0 0 6px;color:{mailer.MUTED}">{esc(shoe_brand)}</p>{image}'
        f'<p style="font:700 32px {mailer.FONT};margin:0">${current_price:.2f}</p>'
        f'<p style="margin:2px 0 18px;color:{mailer.MUTED}">at {esc(retailer)} · your target was ${target_price:.2f}</p>'
        f'<p>{mailer.button(buy_link, f"Buy now at {retailer}", mailer.MOSS)}</p>'
        f'<p style="margin-top:22px"><a href="{esc(SITE_URL)}" style="color:{mailer.CLAY}">See more deals</a></p>'
    )
    footer = (f'You set this alert on runningshoedeals.fyi. '
              f'<a href="{esc(unsubscribe)}" style="color:{mailer.MUTED}">Unsubscribe from this alert</a>')
    html = mailer.layout("Price drop", inner, footer)
    plain = (f"Price drop: {shoe_model} is now ${current_price:.2f} at {retailer} "
             f"(your target was ${target_price:.2f}).\n\nBuy: {buy_link}\n\nUnsubscribe: {unsubscribe}")
    return mailer.build_message(email, f"Price drop: {shoe_model} is now ${current_price:.2f}", html, plain)


def send_alert_email(email, shoe_model, shoe_brand, shoe_image, target_price, current_price,
                     retailer, buy_link, alert_id, unsubscribe: Optional[str] = None) -> bool:
    msg = _build_alert_email(email, shoe_model, shoe_brand, shoe_image, target_price, current_price,
                             retailer, buy_link, alert_id, unsubscribe)
    link = unsubscribe or f"{API_URL}/alerts/unsubscribe?id={alert_id}"
    return mailer.send(msg, email, {"List-Unsubscribe": f"<{link}>"})


def send_confirmation_email(email: str, shoe_model: str, target_price: float, confirm_token: str) -> bool:
    return mailer.send(build_confirmation_email(email, shoe_model, target_price, confirm_token), email)


# ─────────────────────────────────────────────────────────────────────────────
# Checker (after each scrape)
# ─────────────────────────────────────────────────────────────────────────────

def _as_utc(value) -> Optional[datetime]:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return None
    if isinstance(value, datetime) and value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value if isinstance(value, datetime) else None


def check_and_fire_alerts(db) -> int:
    """Email every confirmed alert whose shoe is now at or below target (24h cooldown)."""
    alerts_coll, shoes_coll = db["alerts"], db["shoes"]
    active_alerts = list(alerts_coll.find({"active": True}))
    now = datetime.now(timezone.utc)
    fired = 0

    for alert in active_alerts:
        last = _as_utc(alert.get("last_triggered"))
        if last and now - last < COOLDOWN:
            continue
        model, email = alert.get("shoe_model", ""), alert.get("email", "")
        target = float(alert.get("target_price") or 0)
        if not model or not email or target <= 0:
            continue
        shoe = shoes_coll.find_one({"model": model}, {"_id": 0, "retailers": 1, "brand": 1, "image": 1})
        if not shoe:
            continue
        price, retailer, link = current_best(shoe.get("retailers"))
        if price is None or price > target:
            continue
        sent = send_alert_email(
            email=email, shoe_model=model, shoe_brand=shoe.get("brand", ""), shoe_image=shoe.get("image", ""),
            target_price=target, current_price=price, retailer=retailer or "", buy_link=link or "",
            alert_id=str(alert["_id"]), unsubscribe=unsubscribe_url(alert),
        )
        if sent:
            fired += 1
            alerts_coll.update_one({"_id": alert["_id"]}, {"$set": {"last_triggered": now}})

    logger.info("Alert check: %d fired of %d active", fired, len(active_alerts))
    return fired
