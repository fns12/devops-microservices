"""Unit tests for the Stats Service. The database is mocked."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import app as stats  # noqa: E402


@pytest.fixture
def client(monkeypatch):
    saved = []
    data = {"texts": ["Learn Docker and Kubernetes", "Kubernetes scaling with HPA"],
            "events": {"note_created": 3, "note_deleted": 1}}
    monkeypatch.setattr(stats, "save_event", saved.append)
    monkeypatch.setattr(stats, "load_data", lambda: (data["texts"], data["events"]))
    monkeypatch.setattr(stats, "database_ok", lambda: True)
    monkeypatch.setattr(stats, "ANALYSIS_ROUNDS", 10)
    stats.app.config["TESTING"] = True
    with stats.app.test_client() as test_client:
        test_client.saved = saved
        test_client.data = data
        yield test_client


def test_record_valid_event(client):
    response = client.post("/api/events", json={"type": "note_created"})
    assert response.status_code == 201
    assert client.saved == ["note_created"]


def test_unknown_event_is_rejected(client):
    response = client.post("/api/events", json={"type": "hacked"})
    assert response.status_code == 400
    assert client.saved == []


def test_stats_counts(client):
    body = client.get("/api/stats").get_json()
    assert body["total_notes"] == 2
    assert body["notes_created"] == 3
    assert body["notes_deleted"] == 1


def test_stats_top_word(client):
    body = client.get("/api/stats").get_json()
    assert body["top_words"][0] == {"word": "kubernetes", "count": 2}


def test_stats_with_no_notes(client):
    client.data["texts"] = []
    client.data["events"] = {}
    body = client.get("/api/stats").get_json()
    assert body["total_notes"] == 0
    assert body["average_length"] == 0
    assert body["top_words"] == []


def test_top_words_ignores_stop_words():
    words = [w["word"] for w in stats.top_words(["the cat and the dog", "a cat"])]
    assert words[0] == "cat"
    assert "the" not in words and "and" not in words


def test_checksum_is_deterministic():
    assert stats.content_checksum(["abc"], 5) == stats.content_checksum(["abc"], 5)
    assert stats.content_checksum(["abc"], 5) != stats.content_checksum(["abd"], 5)


def test_average_length():
    result = stats.build_stats(["abcd", "ab"], {}, rounds=1)
    assert result["average_length"] == 3.0


def test_health_ok(client):
    assert client.get("/health").get_json()["status"] == "ok"


def test_health_database_down(client, monkeypatch):
    monkeypatch.setattr(stats, "database_ok", lambda: False)
    assert client.get("/health").status_code == 503
