from unittest.mock import MagicMock

import ingest


def _shoe(**overrides):
    base = {
        "model": "Nike Pegasus 41",
        "brand": "Nike",
        "price": "$130.00",
        "image": "img.jpg",
        "retailer": "Nike",
        "link": "link1",
    }
    return {**base, **overrides}


def _collection(existing=None):
    collection = MagicMock()
    collection.find_one.return_value = existing
    return collection


def _only_update(collection):
    collection.update_one.assert_called_once()
    args, kwargs = collection.update_one.call_args
    return args[0], args[1], kwargs


def test_new_shoe_persists_gender_and_category():
    collection = _collection(existing=None)

    ingest.add_shoes_to_db([_shoe(gender="Women's", category="trail")], collection)

    _, update, kwargs = _only_update(collection)
    assert update["$addToSet"]["genders"] == "Women"
    assert update["$set"]["category"] == "trail"
    assert kwargs.get("upsert") is True


def test_existing_retailer_price_increase_is_written():
    existing = {"model": "Nike Pegasus 41", "retailers": [{"retailer": "Nike", "price": "$110.00", "link": "old"}]}
    collection = _collection(existing)

    ingest.add_shoes_to_db([_shoe(price="$140.00", link="new-link")], collection)

    query, update, _ = _only_update(collection)
    assert query == {"model": "Nike Pegasus 41", "retailers.retailer": "Nike"}
    assert update["$set"]["retailers.$.price"] == "$140.00"
    assert update["$set"]["retailers.$.link"] == "new-link"
    assert "retailers.$.last_seen" in update["$set"]


def test_existing_shoe_backfills_missing_gender_only():
    existing = {
        "model": "Nike Pegasus 41",
        "category": "road",
        "retailers": [{"retailer": "Nike", "price": "$130.00", "link": "link1"}],
    }
    collection = _collection(existing)

    ingest.add_shoes_to_db([_shoe(gender="Men's", category="trail")], collection)

    _, update, _ = _only_update(collection)
    assert update["$addToSet"]["genders"] == "Men"
    assert "category" not in update.get("$set", {})


def test_price_history_push_is_capped():
    collection = _collection(existing=None)

    ingest.add_shoes_to_db([_shoe()], collection)

    _, update, _ = _only_update(collection)
    push = update["$push"]["price_history"]
    assert push["$slice"] == -ingest.MAX_PRICE_HISTORY
    assert push["$each"][0]["price_value"] == 130.0


def test_batch_duplicates_collapse_to_lowest_price():
    collection = _collection(existing=None)
    shoes = [_shoe(price="$130.00"), _shoe(price="$99.99", link="cheap"), _shoe(price="$120.00")]

    ingest.add_shoes_to_db(shoes, collection)

    _, update, _ = _only_update(collection)
    retailer = update["$addToSet"]["retailers"]
    assert retailer["price"] == "$99.99"
    assert retailer["link"] == "cheap"


def test_skips_blank_model_names():
    collection = _collection(existing=None)

    ingest.add_shoes_to_db([_shoe(model="  ")], collection)

    collection.update_one.assert_not_called()


def test_ingest_infers_gender_and_category():
    import mongomock
    from ingest import add_shoes_to_db
    coll = mongomock.MongoClient()["t"]["shoes"]
    add_shoes_to_db([{"model": "Speedgoat 6", "brand": "HOKA", "price": "$140", "retailer": "R",
                      "link": "https://r.example/womens-speedgoat-6"}], coll)
    doc = coll.find_one()
    assert doc["genders"] == ["Women"] and doc["category"] == "trail"
