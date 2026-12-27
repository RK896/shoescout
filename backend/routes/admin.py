"""Admin-only endpoints (X-Admin-Key). Scraping itself runs in GitHub Actions, not here."""
import logging
import os
import secrets
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException

import db

logger = logging.getLogger("shoescout")


def require_admin(x_admin_key: Optional[str] = Header(None)) -> None:
    """Reject unless X-Admin-Key matches ADMIN_KEY (constant-time). Locked when ADMIN_KEY is unset."""
    admin_key = os.getenv("ADMIN_KEY", "")
    if not admin_key or not x_admin_key or not secrets.compare_digest(x_admin_key, admin_key):
        raise HTTPException(status_code=403, detail="Forbidden")


router = APIRouter(dependencies=[Depends(require_admin)])


@router.get("/admin/status")
def scraper_status():
    """Latest run per scraper."""
    latest = db.get_db()["scraper_runs"].find({}, {"_id": 0}).sort("started_at", -1).limit(100)
    by_scraper: dict = {}
    for run in latest:
        by_scraper.setdefault(run.get("scraper"), run)
    by_scraper.pop(None, None)
    return {"scrapers": list(by_scraper.values())}


@router.delete("/reviews")
def clear_all_reviews():
    result = db.get_db()["reviews"].delete_many({})
    return {"message": "All reviews cleared", "deleted_count": result.deleted_count}


@router.post("/alerts/check")
def check_alerts():
    from alerts import check_and_fire_alerts
    return {"message": "Alert check complete.", "alerts_fired": check_and_fire_alerts(db.get_db())}
