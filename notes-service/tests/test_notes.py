"""Unit tests for the Notes Service. The database and Stats Service are mocked."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import app as notes  # noqa: E402


@pytest.fixture
def client(monkeypatch):
    store = {"notes": [], "next_id": 1, "events": []}

    def fake_insert(text):
        note_id = store["next_id"]
        store["notes"].insert(0, {"id": note_id, "text": text, "created_at": "2026-01-01T00:00:00"})
        store["next_id"] += 1
        return note_id

    def fake_remove(note_id):
        before = len(store["notes"])
        store["notes"] = [n for n in store["notes"] if n["id"] != note_id]
        return len(store["notes"]) < before

    monkeypatch.setattr(notes, "fetch_notes", lambda: list(store["notes"]))
    monkeypatch.setattr(notes, "insert_note", fake_insert)
    monkeypatch.setattr(notes, "remove_note", fake_remove)
    monkeypatch.setattr(notes, "notify_stats", lambda event: store["events"].append(event) or True)
    monkeypatch.setattr(notes, "database_ok", lambda: True)
    notes.app.config["TESTING"] = True
    with notes.app.test_client() as test_client:
        test_client.store = store
        yield test_client


def test_create_note_returns_201(client):
    response = client.post("/api/notes", json={"text": "Buy milk"})
    assert response.status_code == 201
    assert response.get_json()["text"] == "Buy milk"


def test_created_note_is_listed(client):
    client.post("/api/notes", json={"text": "First"})
    client.post("/api/notes", json={"text": "Second"})
    texts = [n["text"] for n in client.get("/api/notes").get_json()]
    assert texts == ["Second", "First"]


def test_create_note_notifies_stats_service(client):
    client.post("/api/notes", json={"text": "Hello"})
    assert client.store["events"] == ["note_created"]


def test_empty_note_is_rejected(client):
    response = client.post("/api/notes", json={"text": "   "})
    assert response.status_code == 400
    assert "required" in response.get_json()["error"]


def test_too_long_note_is_rejected(client):
    response = client.post("/api/notes", json={"text": "x" * 201})
    assert response.status_code == 400


def test_missing_body_is_rejected(client):
    response = client.post("/api/notes", data="not json", content_type="text/plain")
    assert response.status_code == 400


def test_delete_existing_note(client):
    note_id = client.post("/api/notes", json={"text": "Temp"}).get_json()["id"]
    response = client.delete(f"/api/notes/{note_id}")
    assert response.status_code == 200
    assert client.get("/api/notes").get_json() == []
    assert client.store["events"][-1] == "note_deleted"


def test_delete_missing_note_returns_404(client):
    assert client.delete("/api/notes/999").status_code == 404


def test_health_reports_database(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["database"] == "connected"


def test_health_reports_database_down(client, monkeypatch):
    monkeypatch.setattr(notes, "database_ok", lambda: False)
    assert client.get("/health").status_code == 503


def test_validate_note_strips_whitespace():
    text, error = notes.validate_note({"text": "  padded  "})
    assert text == "padded" and error is None


def test_metrics_endpoint_is_exposed(client):
    response = client.get("/metrics")
    assert response.status_code == 200
    assert b"flask_http_request" in response.data or b"notes_service_info" in response.data
