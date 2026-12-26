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
from pymongo import MongoClient
from pymongo.server_api import ServerApi
from dotenv import load_dotenv

from ingest import add_shoes_to_db

load_dotenv()


def run_all_scrapers():
    uri = os.getenv("MONGO_URI")
    client = MongoClient(uri, server_api=ServerApi('1'))
    db = client["shoe_scout"]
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

    try:
        from embeddings import backfill_missing_embeddings
        print(f"Embedded {backfill_missing_embeddings(db)} new shoes")
    except Exception as e:
        print(f"Embedding backfill failed (non-fatal): {e}")

    # Check price alerts and fire emails
    try:
        from alerts import check_and_fire_alerts
        check_and_fire_alerts(db)
    except Exception as e:
        print(f"Alert check failed (non-fatal): {e}")

    return len(all_shoes)


if __name__ == "__main__":
    run_all_scrapers()
