"""Unit tests for the Frontend Service. Calls to the other services are mocked."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import app as frontend  # noqa: E402


@pytest.fixture
def client(monkeypatch):
    state = {"notes": [{"id": 1, "text": "Existing note"}], "added": [], "deleted": []}

    def fake_add(text):
        if not text.strip():
            return "Note text is required"
        state["added"].append(text)
        return None

    monkeypatch.setattr(frontend, "get_notes", lambda: state["notes"])
    monkeypatch.setattr(frontend, "add_note", fake_add)
    monkeypatch.setattr(frontend, "delete_note", state["deleted"].append)
    monkeypatch.setattr(frontend, "get_stats", lambda: {
        "total_notes": 1, "notes_created": 4, "notes_deleted": 3, "average_length": 13.0,
        "top_words": [{"word": "existing", "count": 1}], "checksum": "abc123"})
    frontend.app.config["TESTING"] = True
    with frontend.app.test_client() as test_client:
        test_client.state = state
        yield test_client


def _raise_service_error(*_args, **_kwargs):
    raise frontend.ServiceError("Notes Service unavailable")


def test_home_page_lists_notes(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Existing note" in response.data
    assert b'id="note-input"' in response.data


def test_add_note_redirects_home(client):
    response = client.post("/add", data={"text": "New note"})
    assert response.status_code == 302
    assert client.state["added"] == ["New note"]


def test_add_empty_note_shows_error(client):
    response = client.post("/add", data={"text": "  "}, follow_redirects=True)
    assert b"Note text is required" in response.data


def test_delete_note(client):
    response = client.post("/delete/1")
    assert response.status_code == 302
    assert client.state["deleted"] == [1]


def test_stats_page_shows_values(client):
    response = client.get("/stats")
    assert response.status_code == 200
    assert b'id="total-notes">1<' in response.data
    assert b'id="notes-created">4<' in response.data


def test_home_page_when_notes_service_down(client, monkeypatch):
    monkeypatch.setattr(frontend, "get_notes", _raise_service_error)
    response = client.get("/")
    assert response.status_code == 503
    assert b"Notes Service unavailable" in response.data


def test_status_all_services_ok(client, monkeypatch):
    monkeypatch.setattr(frontend, "service_health", lambda url: "ok")
    body = client.get("/api/status").get_json()
    assert body["status"] == "ok"
    assert set(body["services"]) == {"frontend", "notes-service", "stats-service"}


def test_status_degraded_when_service_unreachable(client, monkeypatch):
    monkeypatch.setattr(frontend, "service_health",
                        lambda url: "unreachable" if url == frontend.STATS_URL else "ok")
    response = client.get("/api/status")
    assert response.status_code == 503
    assert response.get_json()["services"]["stats-service"] == "unreachable"


def test_version_shown_in_footer(client):
    assert f'id="app-version">{frontend.APP_VERSION}<'.encode() in client.get("/").data


def test_note_text_is_html_escaped(client):
    client.state["notes"] = [{"id": 2, "text": "<script>alert(1)</script>"}]
    response = client.get("/")
    assert b"<script>alert(1)</script>" not in response.data
    assert b"&lt;script&gt;" in response.data
