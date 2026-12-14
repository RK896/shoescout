from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

import main

client = TestClient(main.app)


def test_chat_rejects_overlong_message():
    res = client.post("/chat", json={"message": "x" * (main.MAX_CHAT_MESSAGE_LEN + 1)})
    assert res.status_code == 422


def test_chat_uses_api_query_embedding_not_local_model():
    shoes = MagicMock()
    shoes.find.return_value = [{"model": "Pegasus", "embeddings": [1.0, 0.0]}]
    db = MagicMock()
    db.__getitem__.return_value.find_one.return_value = None

    with patch.object(main, "get_collection", return_value=shoes), \
         patch.object(main, "get_db", return_value=db), \
         patch.object(main, "encode_query_via_api", return_value=[1.0, 0.0]) as encode, \
         patch("chat.get_shoe_recommendation", return_value="Try the Pegasus") as recommend:
        res = client.post("/chat", json={"message": "neutral daily trainer"})

    assert res.status_code == 200
    encode.assert_called_once_with("neutral daily trainer")
    assert recommend.call_args[0][1][0]["model"] == "Pegasus"
