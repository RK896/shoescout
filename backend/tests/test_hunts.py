from datetime import timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient

import hunts
import main
import mailer
from tests.conftest import NOW, make_shoe

client = TestClient(main.app)


def _shoe(model, price, **extra):
    return {"model": model, "brand": "Brooks", "best_price": price, "best_retailer": "Zappos",
            "best_link": "https://zappos.example/x", **extra}


def test_fresh_matches_skips_already_sent_unless_cheaper():
    candidates = [_shoe("Adrenaline", 100), _shoe("Glycerin", 120), _shoe("Ghost", 94)]
    sent = {"Adrenaline": 100, "Ghost": 100}
    assert [m["model"] for m in hunts.fresh_matches(candidates, sent)] == ["Glycerin", "Ghost"]


def test_sent_key_is_mongo_safe():
    assert hunts.sent_key("Gel-Nimbus 2.0") == "Gel-Nimbus 2_0"


def _hunt(mongo, **extra):
    doc = {"email": "r@example.com", "brief": "stability trainer under $110", "text": "stability trainer",
           "filters": {"max_price": 110}, "active": True, "token": "stoptoken123", "sent": {},
           "last_sent_at": None, "expires_at": NOW + timedelta(days=30), **extra}
    mongo["hunts"].insert_one(doc)


def test_run_hunts_emails_new_matches_and_records_them(mongo):
    _hunt(mongo)
    sent_mail = []
    search = lambda text, filters: [_shoe("Adrenaline GTS 24", 104.0, is_all_time_low=True)]

    count = hunts.run_hunts(mongo, search, now=NOW, send=lambda m, to, h: sent_mail.append((m, to, h)) or True,
                            note_writer=lambda brief, matches: "The Adrenaline fits.")

    assert count == 1
    msg, to, headers = sent_mail[0]
    assert to == "r@example.com" and "hunts/stop?token=stoptoken123" in headers["List-Unsubscribe"]
    hunt = mongo["hunts"].find_one()
    assert hunt["sent"] == {"Adrenaline GTS 24": 104.0} and hunt["last_sent_at"] is not None

    again = hunts.run_hunts(mongo, search, now=NOW + timedelta(days=3), send=lambda *a: True,
                            note_writer=lambda *a: "")
    assert again == 0


def test_run_hunts_respects_cooldown_and_expiry(mongo):
    _hunt(mongo, last_sent_at=NOW - timedelta(hours=5))
    _hunt(mongo, token="other12345678", expires_at=NOW - timedelta(days=1))
    search = lambda text, filters: [_shoe("New Shoe", 90.0)]
    assert hunts.run_hunts(mongo, search, now=NOW, send=lambda *a: True, note_writer=lambda *a: "") == 0
    assert mongo["hunts"].find_one({"token": "other12345678"})["status"] == "expired"


def test_hunt_email_escapes_brief():
    msg, _ = hunts.build_hunt_email({"email": "r@x.com", "brief": "<img src=x>", "token": "t"},
                                    [_shoe("A", 99.0)], "note <b>")
    html = next(p.get_payload(decode=True).decode() for p in msg.get_payload() if p.get_content_type() == "text/html")
    assert "<img src=x>" not in html and "note &lt;b&gt;" in html


def test_write_note_falls_back_without_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert "new match" in hunts.write_note("x", [_shoe("A", 1)])


def test_create_hunt_parses_brief_and_requires_confirmation(mongo):
    mongo["shoes"].insert_one(make_shoe("Brooks Adrenaline", "Brooks", 100.0))
    with patch.object(mailer, "send", return_value=True) as send:
        body = client.post("/hunts", json={"email": "r@example.com",
                                           "brief": "wide stability trainer under $110"}).json()
    assert body["status"] == "pending"
    assert body["filters"] == {"max_price": 110.0, "width": "wide"}
    send.assert_called_once()
    token = mongo["hunts"].find_one()["confirm_token"]
    assert client.get("/hunts/confirm", params={"token": token}).status_code == 200
    assert mongo["hunts"].find_one()["active"] is True


def test_stop_hunt(mongo):
    _hunt(mongo)
    assert client.get("/hunts/stop", params={"token": "stoptoken123"}).status_code == 200
    assert mongo["hunts"].find_one()["active"] is False


def test_hunt_cap_per_email(mongo, monkeypatch):
    monkeypatch.setattr(hunts, "MAX_HUNTS_PER_EMAIL", 1)
    _hunt(mongo, status="active")
    res = client.post("/hunts", json={"email": "r@example.com", "brief": "anything at all"})
    assert res.status_code == 429


def test_preview_returns_filters(mongo):
    body = client.post("/hunts/preview", json={"brief": "trail shoe under $90"}).json()
    assert body["filters"] == {"max_price": 90.0, "category": "trail"}
