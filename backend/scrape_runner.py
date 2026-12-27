"""
Standalone scraper runner used by GitHub Actions (scraper.yaml).
Imports scrapers directly and writes to MongoDB without starting the FastAPI app.

Scrapers:
- API-based (fast, no browser): Running Warehouse, Dick's, Zappos, Holabird,
  Saucony, Road Runner Sports, ASICS, REI, ON Running, Altra
- Selenium-based (slower, needs browser): Nike, New Balance, Brooks, HOKA,
  Adidas, Fleet Feet, Finish Line
"""
import os
import importlib
from datetime import datetime, timezone
import sys
from dotenv import load_dotenv

load_dotenv()

from db import get_db  # noqa: E402
from ingest import add_shoes_to_db  # noqa: E402


def _step(name, func, *args):
    """Run one post-scrape step; a failure is logged and never stops the others."""
    try:
        print(f"{name}: {func(*args)}")
    except Exception as e:
        print(f"{name} failed (non-fatal): {e}")


def run_post_scrape(db):
    """Everything that turns raw listings into the catalog the site shows."""
    import maintenance
    from alerts import check_and_fire_alerts
    from embeddings import backfill_missing_embeddings
    from hunts import run_hunts

    collection = db["shoes"]
    _step("Hidden non-shoes", maintenance.hide_non_shoes, collection)
    _step("Merged duplicate shoes", maintenance.merge_duplicate_shoes, db)
    _step("Colorways rebuilt from merge backups", maintenance.backfill_colorways_from_backups, db)
    _step("Labeled road/trail and gender", maintenance.classify_existing, collection)
    _step("Stale retailer sweep", maintenance.sweep_stale_retailers, collection)
    _step("Embedded new shoes", backfill_missing_embeddings, db)
    _step("Derived price fields", maintenance.refresh_derived_fields, collection)
    _step("Review stats", maintenance.refresh_review_stats, db)
    _step("Price index", lambda: maintenance.compute_price_index(db)["change_30d"])
    _step("Galaxy points", maintenance.compute_galaxy, db)
    _step("Legacy alerts migrated", maintenance.migrate_legacy_alerts, db)
    if os.getenv("EMAIL_FEATURES", "off").lower() == "on":
        _step("Alerts fired", check_and_fire_alerts, db)
        _step("Deal Hunter emails", run_hunts, db, _hunt_search)


def _hunt_search(text, filters):
    from catalog import prepare_shoe_list
    from routes.shoes import search_catalog
    docs, _, _ = search_catalog(text, filters, limit=20)
    return prepare_shoe_list(docs)


def run_all_scrapers():
    db = get_db()
    collection = db["shoes"]

    all_shoes = []

    scrapers = [
        # API-based scrapers (faster, no Selenium needed)
        ("Running Warehouse", "scraper.runningwarehouse_api", "scrape_runningwarehouse"),
        ("Dick's Sporting Goods", "scraper.dicks", "scrape_dicks"),
        ("Zappos", "scraper.zappos_api", "scrape_zappos"),
        ("Holabird Sports", "scraper.holabird", "scrape_holabird"),
        ("Saucony", "scraper.saucony_api", "scrape_saucony"),
        ("Road Runner Sports", "scraper.roadrunnersports_api", "scrape_roadrunnersports"),
        ("Finish Line", "scraper.finishline", "scrape_finishline"),
        ("ASICS", "scraper.asics", "scrape_asics"),
        ("REI", "scraper.rei", "scrape_rei"),
        ("ON Running", "scraper.on_running", "scrape_on"),
        ("Altra", "scraper.altra", "scrape_altra"),
        ("6pm", "scraper.sixpm", "scrape_sixpm"),
        ("Shoebacca", "scraper.shoebacca", "scrape_shoebacca"),
        # Selenium-based scrapers
        ("Nike", "scraper.nike", "scrape_nike"),
        ("New Balance", "scraper.newbalance", "scrape_newbalance"),
        ("Brooks", "scraper.brooks", "scrape_brooks"),
        ("HOKA", "scraper.hoka", "scrape_hoka"),
        ("Adidas", "scraper.adidas", "scrape_adidas"),
        ("Fleet Feet", "scraper.fleetfeet", "scrape_fleetfeet"),
    ]

    runs_coll = db["scraper_runs"]

    for name, module_path, func_name in scrapers:
        started_at = datetime.now(timezone.utc)
        try:
            module = importlib.import_module(module_path)
            func = getattr(module, func_name)
            shoes = func()
            finished_at = datetime.now(timezone.utc)
            print(f"{name}: scraped {len(shoes)} shoes")
            all_shoes.extend(shoes)
            runs_coll.insert_one({
                "scraper": name,
                "status": "success",
                "count": len(shoes),
                "started_at": started_at,
                "finished_at": finished_at,
                "error": None,
            })
        except Exception as e:
            finished_at = datetime.now(timezone.utc)
            print(f"{name} scraper failed: {e}")
            runs_coll.insert_one({
                "scraper": name,
                "status": "error",
                "count": 0,
                "started_at": started_at,
                "finished_at": finished_at,
                "error": str(e),
            })

    add_shoes_to_db(all_shoes, collection)
    print(f"\nTotal scraped: {len(all_shoes)} shoes stored/updated in MongoDB")
    run_post_scrape(db)
    return len(all_shoes)


if __name__ == "__main__":
    if "--merge-dry-run" in sys.argv:
        import maintenance
        print(maintenance.merge_duplicate_shoes(get_db(), dry_run=True))
    elif "--post-only" in sys.argv:
        run_post_scrape(get_db())
    else:
        run_all_scrapers()
