"""
Backfill review intelligence for stored Reddit reviews (weekly, after the Reddit scrape).

Reviews stored before the widened extraction lack sentiment / miles / fit, and
some legacy rows lack summaries or pros/cons. This job fills them in, capped per
run so cost stays bounded, then refreshes the per-shoe review stats.
Previously this happened lazily inside GET /reviews, on anonymous traffic.
"""
import os
import sys

from dotenv import load_dotenv

load_dotenv()

from db import get_db  # noqa: E402
from maintenance import refresh_review_stats  # noqa: E402

MAX_ENRICHMENTS_PER_RUN = int(os.getenv("MAX_REVIEW_ENRICHMENTS", "300"))


def pending_reviews(database, limit: int) -> list:
    """(shoe_model, review) pairs still missing the enrichment fields."""
    pending = []
    for doc in database["reviews"].find({"reviews": {"$elemMatch": {"enriched": {"$ne": True}}}},
                                        {"_id": 0, "shoe_model": 1, "reviews": 1}):
        for review in doc.get("reviews") or []:
            if not review.get("enriched") and "sentiment" not in review and review.get("post_url"):
                pending.append((doc["shoe_model"], review))
                if len(pending) >= limit:
                    return pending
    return pending


def enrichment_update(review: dict, result: dict) -> dict:
    """$set fields for one review; keeps existing summary/pros/cons when present."""
    fields = {"enriched": True, "sentiment": result.get("sentiment"),
              "miles_reported": result.get("miles_reported"), "fit": result.get("fit")}
    for key in ("summary", "pros", "cons"):
        if not review.get(key) and result.get(key):
            fields[key] = result[key]
    return {f"reviews.$.{key}": value for key, value in fields.items()}


def enrich(database, process, limit: int = MAX_ENRICHMENTS_PER_RUN) -> int:
    done = 0
    for shoe_model, review in pending_reviews(database, limit):
        result = process(review.get("post_text") or review.get("post_title") or "", shoe_model)
        database["reviews"].update_one(
            {"shoe_model": shoe_model, "reviews.post_url": review["post_url"]},
            {"$set": enrichment_update(review, result)},
        )
        done += 1
    return done


if __name__ == "__main__":
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY not set; skipping enrichment")
        sys.exit(0)
    from scraper.reddit_scraper import _process_with_claude
    database = get_db()
    print(f"Enriched {enrich(database, _process_with_claude)} reviews")
    print(f"Review stats refreshed: {refresh_review_stats(database)}")
