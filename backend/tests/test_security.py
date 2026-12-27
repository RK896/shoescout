import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

import main
import rate_limit

client = TestClient(main.app)
ADMIN_ENDPOINTS = [
    ("get", "/admin/status"),
    ("delete", "/reviews"),
    ("post", "/alerts/check"),
]


@pytest.mark.parametrize("method,path", ADMIN_ENDPOINTS)
def test_admin_endpoints_reject_wrong_key(monkeypatch, method, path):
    monkeypatch.setenv("ADMIN_KEY", "correct-key")
    assert getattr(client, method)(path, headers={"X-Admin-Key": "wrong"}).status_code == 403


@pytest.mark.parametrize("method,path", ADMIN_ENDPOINTS)
def test_admin_endpoints_locked_when_key_unset(monkeypatch, method, path):
    monkeypatch.delenv("ADMIN_KEY", raising=False)
    assert getattr(client, method)(path, headers={"X-Admin-Key": ""}).status_code == 403


def test_admin_status_accepts_correct_key(monkeypatch, mongo):
    monkeypatch.setenv("ADMIN_KEY", "correct-key")
    mongo["scraper_runs"].insert_many([
        {"scraper": "Zappos", "status": "success", "started_at": 2},
        {"scraper": "Zappos", "status": "error", "started_at": 1},
    ])
    res = client.get("/admin/status", headers={"X-Admin-Key": "correct-key"})
    assert res.status_code == 200
    assert res.json()["scrapers"] == [{"scraper": "Zappos", "status": "success", "started_at": 2}]


def test_inline_scrape_endpoint_is_gone():
    assert client.post("/scrape").status_code in (404, 405)


def test_cors_allows_production_origin_only():
    allowed = client.options("/shoes", headers={"Origin": "https://runningshoedeals.fyi", "Access-Control-Request-Method": "GET"})
    blocked = client.options("/shoes", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert allowed.headers.get("access-control-allow-origin") == "https://runningshoedeals.fyi"
    assert "access-control-allow-origin" not in blocked.headers


def _request(xff=None, peer="10.0.0.1"):
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "headers": headers, "client": (peer, 1234)})


def test_client_ip_ignores_spoofed_leftmost_forwarded_for(monkeypatch):
    monkeypatch.setattr(rate_limit, "TRUSTED_PROXY_HOPS", 1)
    assert rate_limit.client_ip(_request("6.6.6.6, 203.0.113.9")) == "203.0.113.9"


def test_client_ip_falls_back_to_peer():
    assert rate_limit.client_ip(_request()) == "10.0.0.1"


def test_unhandled_errors_do_not_leak_details(monkeypatch, mongo):
    import db

    def boom():
        raise RuntimeError("mongodb+srv://user:secret@host")

    monkeypatch.setattr(db, "get_collection", boom)
    res = TestClient(main.app, raise_server_exceptions=False).get("/shoes")
    assert res.status_code == 500
    assert "secret" not in res.text
