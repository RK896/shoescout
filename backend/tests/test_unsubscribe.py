from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

import main

client = TestClient(main.app)
VALID_ID = "65a1b2c3d4e5f6a7b8c9d0e1"


def _alerts(matched_count):
    coll = MagicMock()
    coll.update_one.return_value = MagicMock(matched_count=matched_count)
    return coll


def test_unsubscribe_returns_html_confirmation():
    with patch.object(main, "_alerts_collection", return_value=_alerts(1)):
        res = client.get(f"/alerts/unsubscribe?id={VALID_ID}")

    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/html")
    assert "unsubscribed" in res.text.lower()


def test_unsubscribe_unknown_alert_returns_html_404():
    with patch.object(main, "_alerts_collection", return_value=_alerts(0)):
        res = client.get(f"/alerts/unsubscribe?id={VALID_ID}")

    assert res.status_code == 404
    assert res.headers["content-type"].startswith("text/html")


def test_unsubscribe_invalid_id_returns_html_400():
    res = client.get("/alerts/unsubscribe?id=not-an-id")

    assert res.status_code == 400
    assert res.headers["content-type"].startswith("text/html")
