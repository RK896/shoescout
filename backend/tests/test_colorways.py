from fastapi.testclient import TestClient

import main
from colorways import color_keys, merge_colorways
from identity import color_buckets, identify
from ingest import add_shoes_to_db
from maintenance import backfill_colorways_from_backups, merge_duplicate_shoes, refresh_derived_fields
from tests.conftest import NOW

client = TestClient(main.app)


def test_identify_returns_colorway_and_buckets():
    ident = identify("HOKA", "HOKA Bondi 9 Cobalt Blue/Ultramarine")
    assert ident["model"] == "HOKA Bondi 9" and ident["colorway"] == "Cobalt Blue/Ultramarine"
    assert color_buckets(ident["colorway"]) == ["blue"]
    assert color_buckets("Black/Neon Yuzu") == ["black", "yellow"]
    assert identify("HOKA", "HOKA Bondi 9")["colorway"] == ""


def test_merge_colorways_keeps_cheapest_and_image():
    old = [{"name": "Black/White", "price_value": 120, "image": "a.jpg", "colors": ["black", "white"]}]
    new = [{"name": "black/white", "price_value": 100, "image": None, "colors": ["black", "white"]},
           {"name": "Lime", "price_value": 140, "image": "l.jpg", "colors": ["green"]}]
    merged = merge_colorways(old, new)
    assert [(c["name"], c["price_value"], c["image"]) for c in merged] == [("black/white", 100, "a.jpg"), ("Lime", 140, "l.jpg")]
    assert color_keys(merged) == ["black", "white", "green"]


def _listing(model, price, retailer, image):
    return {"brand": "ASICS", "model": model, "price": f"${price}", "retailer": retailer, "link": f"https://{retailer}/{price}",
            "image": image}


def test_ingest_records_colorways(mongo):
    add_shoes_to_db([
        _listing("ASICS GEL-Cumulus 28 Black/Aegean Blue", 140, "Zappos", "black.jpg"),
        _listing("ASICS GEL-Cumulus 28 White/Bluebell", 120, "REI", "white.jpg"),
        _listing("ASICS GEL-Cumulus 28 Black/Aegean Blue", 130, "REI", "black2.jpg"),
    ], mongo["shoes"], timestamp=NOW)
    doc = mongo["shoes"].find_one()
    assert [(c["name"], c["price_value"], c["retailer"]) for c in doc["colorways"]] == [
        ("White/Bluebell", 120.0, "REI"), ("Black/Aegean Blue", 130.0, "REI")]


def test_merge_builds_colorways_and_backfill_uses_backups(mongo):
    mongo["shoes"].insert_many([
        {"model": "HOKA Bondi 9 Grout/Neon Yuzu", "brand": "HOKA", "image": "y.jpg",
         "retailers": [{"retailer": "Zappos", "price": "$150", "link": "z"}]},
        {"model": "HOKA Bondi 9 Black/White", "brand": "HOKA", "image": "b.jpg",
         "retailers": [{"retailer": "REI", "price": "$140", "link": "r"}]},
    ])
    merge_duplicate_shoes(mongo)
    doc = mongo["shoes"].find_one({"model": "HOKA Bondi 9"})
    assert {c["name"]: c["image"] for c in doc["colorways"]} == {"Black/White": "b.jpg", "Grout/Neon Yuzu": "y.jpg"}

    mongo["shoes"].update_one({"_id": doc["_id"]}, {"$set": {"colorways": []}})
    assert backfill_colorways_from_backups(mongo) == 1
    assert len(mongo["shoes"].find_one({"_id": doc["_id"]})["colorways"]) == 2


def test_color_filter_and_detail_payload(mongo):
    mongo["shoes"].insert_many([
        {"model": "A", "brand": "X", "retailers": [{"retailer": "R", "price": "$100"}],
         "colorways": [{"name": "Lime", "colors": ["green"], "price_value": 100}]},
        {"model": "B", "brand": "X", "retailers": [{"retailer": "R", "price": "$90"}],
         "colorways": [{"name": "Black", "colors": ["black"], "price_value": 90}]},
    ])
    refresh_derived_fields(mongo["shoes"], now=NOW)
    shoes = client.get("/shoes", params={"color": "green"}).json()["shoes"]
    assert [s["model"] for s in shoes] == ["A"]
    assert shoes[0]["color_keys"] == ["green"] and shoes[0]["colorway_count"] == 1 and "colorways" not in shoes[0]
    assert client.get("/shoe", params={"model": "A"}).json()["colorways"][0]["name"] == "Lime"
