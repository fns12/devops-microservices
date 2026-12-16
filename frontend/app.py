"""Frontend Service: web user interface for the Notes microservices application.

It has no database of its own. It calls the Notes Service to list, add and
delete notes, and the Stats Service to show statistics.
"""

import logging
import os

import requests
from flask import Flask, jsonify, redirect, render_template_string, request, url_for
from prometheus_flask_exporter import PrometheusMetrics

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("frontend")

NOTES_URL = os.environ.get("NOTES_URL", "http://localhost:5001")
STATS_URL = os.environ.get("STATS_URL", "http://localhost:5002")
APP_VERSION = os.environ.get("APP_VERSION", "1.0")
STUDENT = os.environ.get("STUDENT", "Student")
TIMEOUT = float(os.environ.get("REQUEST_TIMEOUT", "10"))

app = Flask(__name__)
metrics = PrometheusMetrics(app, excluded_paths=["/metrics", "/health"])
metrics.info("frontend_info", "Frontend information", version=APP_VERSION)


class ServiceError(Exception):
    """Raised when a backend microservice cannot be reached."""


# ---------- calls to the other microservices ----------

def get_notes():
    try:
        response = requests.get(f"{NOTES_URL}/api/notes", timeout=TIMEOUT)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as exc:
        raise ServiceError(f"Notes Service unavailable: {exc}") from exc


def add_note(text):
    try:
        response = requests.post(f"{NOTES_URL}/api/notes", json={"text": text}, timeout=TIMEOUT)
        if response.status_code == 400:
            return response.json().get("error", "Invalid note")
        response.raise_for_status()
        return None
    except requests.RequestException as exc:
        raise ServiceError(f"Notes Service unavailable: {exc}") from exc


def delete_note(note_id):
    try:
        requests.delete(f"{NOTES_URL}/api/notes/{note_id}", timeout=TIMEOUT).raise_for_status()
    except requests.RequestException as exc:
        raise ServiceError(f"Notes Service unavailable: {exc}") from exc


def get_stats():
    try:
        response = requests.get(f"{STATS_URL}/api/stats", timeout=TIMEOUT)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as exc:
        raise ServiceError(f"Stats Service unavailable: {exc}") from exc


def service_health(url):
    try:
        response = requests.get(f"{url}/health", timeout=3)
        return response.json().get("status", "error") if response.ok else "error"
    except (requests.RequestException, ValueError):
        return "unreachable"


# ---------- pages ----------

LAYOUT = """<!DOCTYPE html>
<html>
<head>
  <title>{{ title }} - Notes Microservices</title>
  <style>
    body { font-family: Arial, sans-serif; max-width: 720px; margin: 30px auto; color: #222; }
    nav a { margin-right: 16px; }
    form.add { display: flex; gap: 8px; margin: 20px 0; }
    form.add input { flex: 1; padding: 8px; }
    button { padding: 6px 14px; cursor: pointer; }
    li { display: flex; justify-content: space-between; align-items: center;
         padding: 6px 0; border-bottom: 1px solid #ddd; }
    .error { background: #fdecea; color: #a12622; padding: 10px; border-radius: 4px; }
    .card { display: inline-block; min-width: 140px; padding: 12px; margin: 6px 6px 6px 0;
            border: 1px solid #ddd; border-radius: 6px; }
    .card b { display: block; font-size: 24px; }
    footer { margin-top: 30px; color: #666; font-size: 13px; }
  </style>
</head>
<body>
  <h1 id="title">{{ title }}</h1>
  <nav><a id="home-link" href="{{ url_for('home') }}">Notes</a>
       <a id="stats-link" href="{{ url_for('stats_page') }}">Statistics</a></nav>
  {% if error %}<p class="error" id="error">{{ error }}</p>{% endif %}
  {{ body|safe }}
  <footer>Version <span id="app-version">{{ version }}</span> &middot;
          <span id="student">{{ student }}</span></footer>
</body>
</html>
"""

HOME_BODY = """
<form class="add" id="note-form" method="post" action="{{ url_for('add') }}">
  <input id="note-input" name="text" placeholder="Write a note..." maxlength="200" required>
  <button id="add-btn" type="submit">Add Note</button>
</form>
<p id="note-count">Total notes: {{ notes|length }}</p>
<ul id="notes-list">
  {% for note in notes %}
  <li class="note" data-id="{{ note.id }}">
    <span class="note-text">{{ note.text }}</span>
    <form method="post" action="{{ url_for('delete', note_id=note.id) }}">
      <button class="delete-btn" type="submit">Delete</button>
    </form>
  </li>
  {% endfor %}
</ul>
"""

STATS_BODY = """
<div class="card">Total notes <b id="total-notes">{{ s.total_notes }}</b></div>
<div class="card">Notes created <b id="notes-created">{{ s.notes_created }}</b></div>
<div class="card">Notes deleted <b id="notes-deleted">{{ s.notes_deleted }}</b></div>
<div class="card">Average length <b id="average-length">{{ s.average_length }}</b></div>
<h3>Top words</h3>
<ol id="top-words">
  {% for w in s.top_words %}<li>{{ w.word }} ({{ w.count }})</li>{% endfor %}
</ol>
<p>Content checksum: <code id="checksum">{{ s.checksum }}</code></p>
"""


def render(title, body_template, error=None, status=200, **context):
    body = render_template_string(body_template, **context)
    html = render_template_string(LAYOUT, title=title, body=body, error=error,
                                  version=APP_VERSION, student=STUDENT)
    return html, status


@app.route("/")
def home():
    error = request.args.get("error")
    try:
        notes = get_notes()
    except ServiceError as exc:
        return render("Notes App", HOME_BODY, error=str(exc), status=503, notes=[])
    return render("Notes App", HOME_BODY, error=error, notes=notes)


@app.route("/add", methods=["POST"])
def add():
    try:
        error = add_note(request.form.get("text", ""))
    except ServiceError as exc:
        error = str(exc)
    if error:
        return redirect(url_for("home", error=error))
    return redirect(url_for("home"))


@app.route("/delete/<int:note_id>", methods=["POST"])
def delete(note_id):
    try:
        delete_note(note_id)
    except ServiceError as exc:
        return redirect(url_for("home", error=str(exc)))
    return redirect(url_for("home"))


@app.route("/stats")
def stats_page():
    try:
        stats = get_stats()
    except ServiceError as exc:
        return render("Statistics", "", error=str(exc), status=503)
    return render("Statistics", STATS_BODY, s=stats)


@app.route("/api/status")
def status():
    """Shows whether the frontend can reach each microservice and the database."""
    services = {
        "frontend": "ok",
        "notes-service": service_health(NOTES_URL),
        "stats-service": service_health(STATS_URL),
    }
    healthy = all(v == "ok" for v in services.values())
    return jsonify(status="ok" if healthy else "degraded", services=services,
                   version=APP_VERSION), (200 if healthy else 503)


@app.route("/health")
def health():
    return jsonify(service="frontend", status="ok", version=APP_VERSION)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
