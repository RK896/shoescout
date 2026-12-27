from datetime import timedelta

from fastapi.testclient import TestClient

import main
from tests.conftest import NOW, make_shoe

client = TestClient(main.app)


def _ip(ip):
    return {"CF-Connecting-IP": ip}


def _seed(mongo):
    mongo["shoes"].insert_many([make_shoe("Nike Pegasus 41"), make_shoe("Brooks Ghost 17", "Brooks"),
                                {**make_shoe("Hidden Spray"), "hidden": True}])


def test_one_vote_per_visitor_and_unvote(mongo):
    _seed(mongo)
    first = client.post("/votes", json={"model": "Nike Pegasus 41"}, headers=_ip("1.1.1.1")).json()
    again = client.post("/votes", json={"model": "Nike Pegasus 41"}, headers=_ip("1.1.1.1")).json()
    other = client.post("/votes", json={"model": "Nike Pegasus 41"}, headers=_ip("2.2.2.2")).json()
    assert (first["vote_count"], again["vote_count"], other["vote_count"]) == (1, 1, 2)
    assert again["message"] == "Already voted"

    undone = client.delete("/votes", params={"model": "Nike Pegasus 41"}, headers=_ip("1.1.1.1")).json()
    assert undone["vote_count"] == 1
    assert client.delete("/votes", params={"model": "Nike Pegasus 41"}, headers=_ip("1.1.1.1")).json()["vote_count"] == 1


def test_votes_store_no_raw_ip(mongo):
    _seed(mongo)
    client.post("/votes", json={"model": "Nike Pegasus 41"}, headers=_ip("9.8.7.6"))
    vote = mongo["votes"].find_one()
    assert "9.8.7.6" not in str(vote) and len(vote["voter"]) == 32


def test_cannot_vote_for_unknown_or_hidden(mongo):
    _seed(mongo)
    assert client.post("/votes", json={"model": "Nope"}).status_code == 404
    assert client.post("/votes", json={"model": "Hidden Spray"}).status_code == 404


def test_popular_all_time_and_week(mongo):
    _seed(mongo)
    for ip in ("1.1.1.1", "2.2.2.2"):
        client.post("/votes", json={"model": "Brooks Ghost 17"}, headers=_ip(ip))
    client.post("/votes", json={"model": "Nike Pegasus 41"}, headers=_ip("3.3.3.3"))
    mongo["votes"].update_one({"model": "Nike Pegasus 41"}, {"$set": {"created_at": NOW - timedelta(days=30)}})

    all_time = client.get("/popular").json()["shoes"]
    assert [(s["model"], s["vote_count"]) for s in all_time] == [("Brooks Ghost 17", 2), ("Nike Pegasus 41", 1)]
    week = client.get("/popular", params={"period": "week"}).json()["shoes"]
    assert [(s["model"], s["votes_7d"]) for s in week] == [("Brooks Ghost 17", 2)]


def test_email_features_paused_by_default(mongo, monkeypatch):
    monkeypatch.delenv("EMAIL_FEATURES")
    _seed(mongo)
    res = client.post("/alerts", json={"email": "a@example.com", "shoe_model": "Nike Pegasus 41", "target_price": 90})
    assert res.status_code == 503
    assert client.post("/hunts", json={"email": "a@example.com", "brief": "trail shoe"}).status_code == 503
