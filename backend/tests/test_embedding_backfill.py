from unittest.mock import MagicMock, patch

import embeddings


def _db(shoes_missing, review_doc=None):
    shoes = MagicMock()
    shoes.find.return_value = shoes_missing
    reviews = MagicMock()
    reviews.find_one.return_value = review_doc
    return {"shoes": shoes, "reviews": reviews}


def test_backfill_writes_embeddings_only_for_missing_shoes():
    db = _db([{"model": "Pegasus", "brand": "Nike", "retailers": []}],
             review_doc={"reviews": [{"summary": "bouncy", "pros": ["light"], "cons": []}]})

    with patch.object(embeddings, "encode_batch_via_api", return_value=[[0.1, 0.2]]) as encode:
        written = embeddings.backfill_missing_embeddings(db)

    assert written == 1
    assert db["shoes"].find.call_args[0][0] == {"embeddings": {"$exists": False}}
    assert "bouncy" in encode.call_args[0][0][0]
    db["shoes"].update_one.assert_called_once_with({"model": "Pegasus"}, {"$set": {"embeddings": [0.1, 0.2]}})


def test_backfill_is_noop_when_cohere_unavailable():
    db = _db([{"model": "Pegasus", "brand": "Nike", "retailers": []}])

    with patch.object(embeddings, "encode_batch_via_api", return_value=None):
        written = embeddings.backfill_missing_embeddings(db)

    assert written == 0
    db["shoes"].update_one.assert_not_called()
