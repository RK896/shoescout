"""MongoDB access: one lazily created client per process (fork-safe under gunicorn)."""
import logging
import os

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.server_api import ServerApi

logger = logging.getLogger("shoescout")

DB_NAME = "shoe_scout"
SCRAPER_RUN_TTL_SECONDS = 30 * 24 * 3600

_db = None
_indexes_ensured = False


def get_db():
    global _db
    if _db is None:
        client = MongoClient(os.getenv("MONGO_URI"), server_api=ServerApi("1"))
        _db = client[DB_NAME]
    return _db


def get_collection():
    """The shoes collection; ensures indexes on first use."""
    global _indexes_ensured
    database = get_db()
    if not _indexes_ensured:
        _indexes_ensured = True
        ensure_indexes(database)
    return database["shoes"]


def _create(collection, keys, **options) -> None:
    try:
        collection.create_index(keys, **options)
    except Exception:
        logger.exception("Index creation failed on %s %s", collection.name, keys)


def ensure_indexes(database) -> None:
    shoes = database["shoes"]
    _create(shoes, [("model", ASCENDING)], unique=True)
    for field in ("brand", "best_price", "discount_pct", "retailers.retailer", "size_keys", "genders", "category",
                  "color_keys"):
        _create(shoes, [(field, ASCENDING)])

    alerts = database["alerts"]
    _create(alerts, [("email", ASCENDING)])
    _create(alerts, [("shoe_model", ASCENDING), ("active", ASCENDING)])
    _create(alerts, [("confirm_token", ASCENDING)], sparse=True)
    _create(alerts, [("unsubscribe_token", ASCENDING)], sparse=True)

    _create(database["hunts"], [("email", ASCENDING), ("active", ASCENDING)])
    _create(database["hunts"], [("token", ASCENDING)], unique=True, sparse=True)
    _create(database["subscribers"], [("email", ASCENDING)], unique=True)
    _create(database["reviews"], [("shoe_model", ASCENDING)])
    _create(database["votes"], [("model", ASCENDING), ("voter", ASCENDING)], unique=True)
    _create(database["votes"], [("created_at", DESCENDING)])
    _create(shoes, [("vote_count", DESCENDING)])
    _create(shoes, [("model_key", ASCENDING)])
    _create(database["scraper_runs"], [("started_at", DESCENDING)],
            expireAfterSeconds=SCRAPER_RUN_TTL_SECONDS, name="started_at_ttl")
