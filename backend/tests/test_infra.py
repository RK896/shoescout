from unittest.mock import MagicMock, patch

import mongomock

import db
import mailer


def test_ensure_indexes_creates_ttl_and_unique_indexes():
    database = mongomock.MongoClient()["t"]
    db.ensure_indexes(database)
    assert database["shoes"].index_information()["model_1"]["unique"] is True
    ttl = database["scraper_runs"].index_information()["started_at_ttl"]
    assert ttl["expireAfterSeconds"] == db.SCRAPER_RUN_TTL_SECONDS


def test_ensure_indexes_survives_failures():
    database = MagicMock()
    database.__getitem__.return_value.create_index.side_effect = RuntimeError("dup keys")
    db.ensure_indexes(database)  # logs, does not raise


def test_mailer_skips_when_unconfigured(monkeypatch):
    monkeypatch.setattr(mailer, "SMTP_USER", "")
    assert mailer.send(mailer.build_message("a@x.com", "s", "<p>h</p>", "p"), "a@x.com") is False


def test_mailer_sends_with_headers(monkeypatch):
    monkeypatch.setattr(mailer, "SMTP_USER", "me@x.com")
    monkeypatch.setattr(mailer, "SMTP_PASSWORD", "pw")
    with patch("smtplib.SMTP") as smtp:
        msg = mailer.build_message("a@x.com", "s", "<p>h</p>", "p")
        assert mailer.send(msg, "a@x.com", {"List-Unsubscribe": "<https://u>"}) is True
    server = smtp.return_value.__enter__.return_value
    server.sendmail.assert_called_once()
    assert msg["List-Unsubscribe"] == "<https://u>"


def test_mailer_reports_failure(monkeypatch):
    monkeypatch.setattr(mailer, "SMTP_USER", "me@x.com")
    monkeypatch.setattr(mailer, "SMTP_PASSWORD", "pw")
    with patch("smtplib.SMTP", side_effect=OSError("down")):
        assert mailer.send(mailer.build_message("a@x.com", "s", "h", "p"), "a@x.com") is False


def test_layout_escapes_nothing_itself_but_esc_does():
    assert mailer.esc('<a href="x">') == "&lt;a href=&quot;x&quot;&gt;"
