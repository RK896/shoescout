from datetime import timedelta

import enrich_reviews
import maintenance
from tests.conftest import NOW, history, make_shoe


def test_sweep_removes_stale_retailers_and_stamps_legacy(mongo):
    shoe = make_shoe("X")
    shoe["retailers"] += [
        {"retailer": "Old", "price": "$1", "last_seen": NOW - timedelta(days=30)},
        {"retailer": "Legacy", "price": "$2"},
    ]
    mongo["shoes"].insert_one(shoe)

    maintenance.sweep_stale_retailers(mongo["shoes"], now=NOW)

    retailers = {r["retailer"]: r for r in mongo["shoes"].find_one()["retailers"]}
    assert set(retailers) == {"Running Warehouse", "Legacy"}
    assert retailers["Legacy"]["last_seen"] is not None


def test_refresh_derived_fields_stores_query_fields(mongo):
    mongo["shoes"].insert_one(make_shoe("X", price=90.0, price_history=history("Running Warehouse", [140] * 40),
                                        size_variants=[{"size": "10 1/2", "width": "2E"}]))
    assert maintenance.refresh_derived_fields(mongo["shoes"], now=NOW) == 1
    doc = mongo["shoes"].find_one()
    assert doc["best_price"] == 90.0 and doc["size_keys"] == ["10.5", "?:10.5"] and doc["width_keys"] == ["wide"]


def test_summarize_reviews():
    reviews = [
        {"sentiment": "positive", "miles_reported": 300, "fit": "runs small"},
        {"sentiment": "positive", "miles_reported": 500, "fit": "runs small"},
        {"sentiment": "negative", "fit": "true to size"},
        {"sentiment": "bogus", "miles_reported": 99999},
    ]
    stats = maintenance.summarize_reviews(reviews)
    assert stats == {"count": 4, "positive_pct": 67, "median_miles": 500, "miles_reports": 2,
                     "fit": "runs small", "fit_pct": 67}


def test_refresh_review_stats_writes_to_shoes(mongo):
    mongo["shoes"].insert_one(make_shoe("X"))
    mongo["reviews"].insert_one({"shoe_model": "X", "reviews": [{"sentiment": "positive"}]})
    maintenance.refresh_review_stats(mongo)
    assert mongo["shoes"].find_one()["review_stats"]["positive_pct"] == 100


def test_price_index_rebased_to_100(mongo):
    mongo["shoes"].insert_many([
        make_shoe("A", price_history=history("R", [100, 90])),
        make_shoe("B", price_history=history("R", [200, 180])),
    ])
    doc = maintenance.compute_price_index(mongo, now=NOW)
    assert [p["value"] for p in doc["series"]] == [100.0, 90.0]
    assert mongo["site_stats"].find_one({"_id": "price_index"})["basket_size"] == 2


def test_galaxy_projects_points(mongo):
    mongo["shoes"].insert_many([make_shoe(m, embeddings=v) for m, v in
                                [("A", [1, 0, 0]), ("B", [0, 1, 0]), ("C", [0, 0, 1]), ("D", [1, 1, 0])]])
    assert maintenance.compute_galaxy(mongo, now=NOW) == 4
    points = mongo["site_stats"].find_one({"_id": "galaxy"})["points"]
    assert all(-1 <= p["x"] <= 1 and -1 <= p["y"] <= 1 for p in points)


def test_migrate_legacy_alerts(mongo):
    mongo["alerts"].insert_many([{"active": True}, {"active": False}, {"active": True, "status": "pending"}])
    assert maintenance.migrate_legacy_alerts(mongo) == 1
    assert sorted(a["status"] for a in mongo["alerts"].find()) == ["active", "cancelled", "pending"]


def test_enrich_reviews_fills_missing_fields_once(mongo):
    mongo["reviews"].insert_one({"shoe_model": "X", "reviews": [
        {"post_url": "a", "post_text": "ran 400 miles", "summary": "keep me"},
        {"post_url": "b", "post_text": "done", "sentiment": "positive"},
    ]})
    calls = []

    def process(text, model):
        calls.append(text)
        return {"summary": "new", "pros": ["light"], "cons": [], "sentiment": "positive",
                "miles_reported": 400, "fit": None}

    assert enrich_reviews.enrich(mongo, process) == 1
    first = mongo["reviews"].find_one()["reviews"][0]
    assert first["summary"] == "keep me" and first["pros"] == ["light"] and first["miles_reported"] == 400
    assert enrich_reviews.enrich(mongo, process) == 0
    assert calls == ["ran 400 miles"]


def test_classify_existing_labels_category_and_genders(mongo):
    mongo["shoes"].insert_many([
        {"model": "HOKA Speedgoat 6", "aliases": ["Women's HOKA Speedgoat 6 Black"], "category": None,
         "retailers": [{"link": "https://x/mens-speedgoat"}]},
        {"model": "Brooks Ghost 17", "category": None, "genders": []},
        {"model": "Nike Pegasus 41", "category": "road", "genders": ["Men"]},
    ])
    assert maintenance.classify_existing(mongo["shoes"]) == 2
    speedgoat = mongo["shoes"].find_one({"model": "HOKA Speedgoat 6"})
    assert speedgoat["category"] == "trail" and speedgoat["genders"] == ["Men", "Women"]
    ghost = mongo["shoes"].find_one({"model": "Brooks Ghost 17"})
    assert ghost["category"] == "road" and ghost["genders"] == []
