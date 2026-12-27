from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import alerts
from alerts import _build_alert_email, check_and_fire_alerts
from tests.conftest import make_shoe


def _alert(**extra):
    return {"email": "user@example.com", "shoe_model": "Nike Pegasus 41", "target_price": 100.0,
            "active": True, "last_triggered": None, "unsubscribe_token": "tok123", **extra}


@patch("alerts.send_alert_email", return_value=True)
def test_fires_when_price_at_or_below_target(send, mongo):
    mongo["shoes"].insert_one(make_shoe("Nike Pegasus 41", price=90.0))
    mongo["alerts"].insert_one(_alert())

    assert check_and_fire_alerts(mongo) == 1
    assert send.call_args.kwargs["unsubscribe"].endswith("/alerts/unsubscribe?token=tok123")
    assert mongo["alerts"].find_one()["last_triggered"] is not None


@patch("alerts.send_alert_email", return_value=True)
def test_no_fire_above_target_or_inactive(send, mongo):
    mongo["shoes"].insert_one(make_shoe("Nike Pegasus 41", price=120.0))
    mongo["alerts"].insert_many([_alert(), _alert(active=False, target_price=200)])
    assert check_and_fire_alerts(mongo) == 0
    send.assert_not_called()


@patch("alerts.send_alert_email", return_value=True)
def test_cooldown(send, mongo):
    mongo["shoes"].insert_one(make_shoe("Nike Pegasus 41", price=90.0))
    mongo["alerts"].insert_one(_alert(last_triggered=datetime.now(timezone.utc) - timedelta(hours=2)))
    assert check_and_fire_alerts(mongo) == 0


def _html(msg):
    return next(p.get_payload(decode=True).decode() for p in msg.get_payload() if p.get_content_type() == "text/html")


def test_alert_email_escapes_scraped_fields_and_links_unsubscribe():
    msg = _build_alert_email("u@example.com", "Pegasus <script>", "Nike", "", 100.0, 90.0, "Nike",
                             "https://nike.com/p", "abc123")
    html = _html(msg)
    assert "<script>" not in html and "Pegasus &lt;script&gt;" in html
    assert f"{alerts.API_URL}/alerts/unsubscribe?id=abc123" in html


def test_confirmation_email_links_confirm_endpoint():
    html = _html(alerts.build_confirmation_email("u@example.com", "Ghost <b>", 99.0, "tok"))
    assert f"{alerts.API_URL}/alerts/confirm?token=tok" in html
    assert "Ghost &lt;b&gt;" in html
