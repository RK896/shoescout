import pytest

from classify import is_shoe
from identity import canonical_brand, identify
from ingest import add_shoes_to_db
from maintenance import hide_non_shoes, merge_duplicate_shoes
from tests.conftest import NOW, history

SAME_SHOE = [
    [("ASICS", "ASICS GEL-Cumulus 28 Black/Aegean Blue"), ("ASICS", "ASICS GEL-Cumulus 28 Running Shoe"),
     ("ASICS", "Men's ASICS Gel-Cumulus® 28"), ("ASICS", "GEL-Cumulus 28 (Wide)")],
    [("ASICS", "ASICS DynaBlast 5 Running Shoe"), ("ASICS", "ASICS Dynablast 5")],
    [("Brooks", "Brooks Revel 8 Primer Blackened Pearl"), ("Brooks", "Brooks Revel 8 White/Chateau Grey")],
    [("Nike", "Nike Air Zoom Pegasus 41"), ("Nike", "Pegasus 41"), ("Nike", "Nike Pegasus 41 Women's")],
    [("New", "New Balance Fresh Foam X 1080v13 Black/White"), ("New Balance", "1080v13")],
    [("On Running", "On Cloudmonster 2"), ("On", "Cloudmonster 2")],
    [("Craft", "Craft Xplor Pro Green"), ("Craft", "Craft Xplor Pro Grey")],
    [("Hoka", "Hoka Clifton 9 Gtx Black Black 1"), ("HOKA", "HOKA Clifton 9 GTX")],
    [("Mizuno", "Mizuno Wave Sky 9 Baritone Blue/Citrus"), ("Mizuno", "Mizuno Wave Sky 9 Deep Abyss Silver"),
     ("On", "Mizuno Wave Sky 9 Mercury Baritone Bl"), ("Mizuno", "Mizuno Wave Sky 9")],
    [("ASICS", "ASICS GT 2000 14"), ("ASICS", "Asics Gt2000 14"), ("ASICS", "ASICS GT-2000 14 Dark Teal/White")],
]
DIFFERENT_SHOES = [
    ("Nike", "Pegasus 40"), ("Nike", "Pegasus 41"), ("Nike", "Pegasus Trail 5"), ("Nike", "Pegasus Trail 5 GORE-TEX"),
    ("HOKA", "Speedgoat 6"), ("HOKA", "Speedgoat 6 GTX"), ("Brooks", "Ghost 16"), ("Brooks", "Ghost Max 2"),
    ("ASICS", "Novablast 4"), ("ASICS", "Novablast 4 TR"), ("Mizuno", "Wave Sky 8"), ("Mizuno", "Wave Sky 9"), ("Saucony", "Endorphin Speed 4"), ("Saucony", "Endorphin Pro 4"),
]


@pytest.mark.parametrize("variants", SAME_SHOE)
def test_variants_share_one_key(variants):
    assert len({identify(brand, model)["model_key"] for brand, model in variants}) == 1


def test_distinct_shoes_keep_distinct_keys():
    keys = [identify(brand, model)["model_key"] for brand, model in DIFFERENT_SHOES]
    assert len(set(keys)) == len(keys)


def test_display_name_is_clean():
    assert identify("ASICS", "Men's ASICS GEL-Cumulus® 28 Black/Aegean Blue Running Shoe")["model"] == "ASICS GEL-Cumulus 28"


@pytest.mark.parametrize("brand,model,expected", [
    ("On Running", "Cloudsurfer", "On"), ("Puma", "Deviate Nitro 3", "PUMA"), ("adidas Terrex", "Agravic", "adidas"),
    ("New", "New Balance 880v14", "New Balance"), ("Men's", "Men's Brooks Ghost 17", "Brooks"),
    ("The", "The North Face Vectiv", "The North Face"), ("Best Seller", "HOKA Clifton 9", "HOKA"),
    ("On", "Mizuno Wave Sky 9 Mercury Baritone Bl", "Mizuno"), ("Nike", "Chicago White Sox Nike Air Max 270", "Nike"),
])
def test_canonical_brand(brand, model, expected):
    assert canonical_brand(brand, model) == expected


@pytest.mark.parametrize("listing,expected", [
    ({"brand": "2Toms", "model": "2Toms Stink Free Shoe & Gear Spray"}, False),
    ({"brand": "Brooks", "model": "Brooks Run Visible Insulated Vest 2.0"}, False),
    ({"brand": "OOFOS", "model": "OOFOS OOriginal Sandal"}, False),
    ({"brand": "Feetures", "model": "Elite Light Cushion"}, False),
    ({"brand": "Brooks", "model": "Brooks Ghost 17"}, True),
    ({"brand": "ASICS", "model": "ASICS GEL-Kayano 31"}, True),
])
def test_is_shoe(listing, expected):
    assert is_shoe(listing) is expected


def _listing(model, price, retailer, link="https://x", brand="ASICS", **extra):
    return {"brand": brand, "model": model, "price": f"${price}", "retailer": retailer, "link": link, **extra}


def test_ingest_collapses_colorways_to_cheapest_per_retailer(mongo):
    add_shoes_to_db([
        _listing("ASICS GEL-Cumulus 28 Black/Blue", 140, "Zappos", "https://z/black"),
        _listing("ASICS GEL-Cumulus 28 White/Grey", 120, "Zappos", "https://z/white"),
        _listing("Men's ASICS Gel-Cumulus 28 Running Shoe", 135, "REI"),
        _listing("2Toms Stink Free Spray", 12, "REI", brand="2Toms"),
    ], mongo["shoes"], timestamp=NOW)

    [doc] = list(mongo["shoes"].find())
    assert doc["model"] == "ASICS GEL-Cumulus 28" and doc["model_key"] == "asics:gelcumulus28"
    prices = {r["retailer"]: (r["price"], r["link"]) for r in doc["retailers"]}
    assert prices == {"Zappos": ("$120", "https://z/white"), "REI": ("$135", "https://x")}
    assert doc["genders"] == ["Men"]


def test_ingest_finds_existing_doc_by_key(mongo):
    mongo["shoes"].insert_one({"model": "ASICS Dynablast 5", "model_key": "asics:dynablast5", "brand": "ASICS",
                               "retailers": []})
    add_shoes_to_db([_listing("ASICS DynaBlast 5 Running Shoe", 100, "REI")], mongo["shoes"], timestamp=NOW)
    [doc] = list(mongo["shoes"].find())
    assert doc["model"] == "ASICS Dynablast 5" and doc["retailers"][0]["retailer"] == "REI"
    assert "ASICS DynaBlast 5 Running Shoe" in doc["aliases"]


def _doc(model, retailers, brand="ASICS", **extra):
    return {"model": model, "brand": brand,
            "retailers": [{"retailer": r, "price": f"${p}", "link": f"https://{r}", "last_seen": NOW} for r, p in retailers],
            **extra}


def test_merge_duplicate_shoes_combines_and_backs_up(mongo):
    mongo["shoes"].insert_many([
        _doc("ASICS GEL-Cumulus 28 Black/Blue", [("Zappos", 140), ("REI", 130)],
             price_history=history("Zappos", [140, 140]), gender="Men's", embeddings=[0.1]),
        _doc("ASICS GEL-Cumulus 28 White", [("Zappos", 120)], price_history=history("Zappos", [120]), gender="Women"),
        _doc("Brooks Ghost 17", [("REI", 150)], brand="Brooks", gender="Men"),
    ])
    mongo["reviews"].insert_many([
        {"shoe_model": "ASICS GEL-Cumulus 28 White", "reviews": [{"post_url": "a"}]},
        {"shoe_model": "ASICS GEL-Cumulus 28 Black/Blue", "reviews": [{"post_url": "b"}]},
    ])

    preview = merge_duplicate_shoes(mongo, dry_run=True)
    assert preview == {"groups_merged": 1, "docs_removed": 1, "renamed": 0}
    assert mongo["shoes"].count_documents({}) == 3

    merge_duplicate_shoes(mongo)

    cumulus = mongo["shoes"].find_one({"model": "ASICS GEL-Cumulus 28"})
    assert mongo["shoes"].count_documents({}) == 2
    assert {r["retailer"]: r["price"] for r in cumulus["retailers"]} == {"Zappos": "$120", "REI": "$130"}
    assert cumulus["genders"] == ["Men", "Women"] and "gender" not in cumulus and "embeddings" not in cumulus
    assert len(cumulus["price_history"]) == 3
    assert mongo["shoes_merge_backup"].count_documents({}) == 2
    review_doc = mongo["reviews"].find_one({"shoe_model": "ASICS GEL-Cumulus 28"})
    assert sorted(r["post_url"] for r in review_doc["reviews"]) == ["a", "b"]
    assert mongo["reviews"].count_documents({}) == 1
    assert mongo["shoes"].find_one({"model": "Brooks Ghost 17"})["genders"] == ["Men"]

    assert merge_duplicate_shoes(mongo) == {"groups_merged": 0, "docs_removed": 0, "renamed": 0}


def test_hide_non_shoes_is_reversible_flag(mongo):
    mongo["shoes"].insert_many([_doc("2Toms Spray", [("REI", 12)], brand="2Toms"), _doc("ASICS GEL-Kayano 31", [("REI", 160)])])
    assert hide_non_shoes(mongo["shoes"]) == 1
    assert mongo["shoes"].find_one({"model": "2Toms Spray"})["hidden"] is True
    assert mongo["shoes"].count_documents({"hidden": True}) == 1
