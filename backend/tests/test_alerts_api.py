from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import alerts
import main
from tests.conftest import make_shoe

client = TestClient(main.app)


@pytest.fixture
def shop(mongo):
    mongo["shoes"].insert_one(make_shoe("Nike Pegasus 41", price=130.0))
    return mongo


def _create(email="runner@example.com", target=100):
    return client.post("/alerts", json={"email": email, "shoe_model": "Nike Pegasus 41", "target_price": target})


def test_new_email_gets_pending_alert_and_confirmation(shop):
    with patch.object(alerts, "send_confirmation_email", return_value=True) as send:
        body = _create().json()
    assert body["status"] == "pending" and body["current_price"] == 130.0
    alert = shop["alerts"].find_one()
    assert alert["active"] is False and alert["confirm_token"] and alert["unsubscribe_token"]
    send.assert_called_once()


def test_confirm_link_activates_and_verifies_email(shop):
    with patch.object(alerts, "send_confirmation_email", return_value=True):
        _create()
    token = shop["alerts"].find_one()["confirm_token"]

    res = client.get("/alerts/confirm", params={"token": token})

    assert res.status_code == 200 and "text/html" in res.headers["content-type"]
    assert shop["alerts"].find_one()["active"] is True
    assert shop["subscribers"].find_one({"email": "runner@example.com"})["verified_at"]


def test_verified_email_skips_confirmation(shop):
    shop["subscribers"].insert_one({"email": "runner@example.com", "verified_at": 1})
    with patch.object(alerts, "send_confirmation_email") as send:
        assert _create().json()["status"] == "active"
    send.assert_not_called()


def test_repeat_alert_updates_target(shop):
    with patch.object(alerts, "send_confirmation_email", return_value=True):
        _create(target=100)
        body = _create(target=95).json()
    assert body["message"] == "Alert updated."
    assert shop["alerts"].count_documents({}) == 1
    assert shop["alerts"].find_one()["target_price"] == 95


@pytest.mark.parametrize("payload", [
    {"email": "not-an-email", "shoe_model": "Nike Pegasus 41", "target_price": 100},
    {"email": "a@example.com", "shoe_model": "Nike Pegasus 41", "target_price": 0},
    {"email": "a@example.com", "shoe_model": "Nike Pegasus 41", "target_price": 99999},
])
def test_invalid_alerts_rejected(shop, payload):
    assert client.post("/alerts", json=payload).status_code == 422


def test_per_email_cap(shop, monkeypatch):
    monkeypatch.setattr(alerts, "MAX_ACTIVE_ALERTS_PER_EMAIL", 1)
    shop["alerts"].insert_one({"email": "runner@example.com", "shoe_model": "Other", "status": "active"})
    assert _create().status_code == 429


def test_unknown_shoe_404(shop):
    res = client.post("/alerts", json={"email": "a@example.com", "shoe_model": "Nope", "target_price": 50})
    assert res.status_code == 404


def test_listing_alerts_by_email_is_no_longer_public(shop):
    assert client.get("/alerts", params={"email": "runner@example.com"}).status_code in (404, 405)


def test_unsubscribe_by_token(shop):
    shop["alerts"].insert_one({"email": "a@example.com", "active": True, "unsubscribe_token": "tok_" + "x" * 20})
    res = client.get("/alerts/unsubscribe", params={"token": "tok_" + "x" * 20})
    assert res.status_code == 200 and "unsubscribed" in res.text.lower()
    assert shop["alerts"].find_one()["active"] is False


def test_unsubscribe_legacy_id_still_works(shop):
    alert_id = shop["alerts"].insert_one({"email": "a@example.com", "active": True}).inserted_id
    assert client.get("/alerts/unsubscribe", params={"id": str(alert_id)}).status_code == 200


def test_unsubscribe_bad_links(shop):
    assert client.get("/alerts/unsubscribe", params={"id": "nope"}).status_code == 400
    assert client.get("/alerts/unsubscribe", params={"token": "missing-token-123"}).status_code == 404
