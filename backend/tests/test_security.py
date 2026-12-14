from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

import main

client = TestClient(main.app)
ADMIN_ENDPOINTS = [
    ("get", "/admin/status"),
    ("post", "/scrape"),
    ("delete", "/reviews"),
    ("post", "/scrape_reviews"),
    ("post", "/alerts/check"),
]


@pytest.mark.parametrize("method,path", ADMIN_ENDPOINTS)
def test_admin_endpoints_reject_wrong_key(monkeypatch, method, path):
    monkeypatch.setenv("ADMIN_KEY", "correct-key")
    res = getattr(client, method)(path, headers={"X-Admin-Key": "wrong"})
    assert res.status_code == 403


@pytest.mark.parametrize("method,path", ADMIN_ENDPOINTS)
def test_admin_endpoints_locked_when_key_unset(monkeypatch, method, path):
    monkeypatch.delenv("ADMIN_KEY", raising=False)
    res = getattr(client, method)(path, headers={"X-Admin-Key": ""})
    assert res.status_code == 403


def test_admin_status_accepts_correct_key(monkeypatch):
    monkeypatch.setenv("ADMIN_KEY", "correct-key")
    db = MagicMock()
    db.__getitem__.return_value.find.return_value.sort.return_value.limit.return_value = []
    with patch.object(main, "get_db", return_value=db):
        res = client.get("/admin/status", headers={"X-Admin-Key": "correct-key"})
    assert res.status_code == 200


def test_cors_allows_production_origin_only():
    allowed = client.options("/shoes", headers={"Origin": "https://runningshoedeals.fyi", "Access-Control-Request-Method": "GET"})
    blocked = client.options("/shoes", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert allowed.headers.get("access-control-allow-origin") == "https://runningshoedeals.fyi"
    assert "access-control-allow-origin" not in blocked.headers
