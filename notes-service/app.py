"""Notes Service: REST API that stores notes in PostgreSQL.

Every create/delete is reported to the Stats Service as an activity event.
"""

import logging
import os
import time

import psycopg2
import psycopg2.extras
import requests
from flask import Flask, jsonify, request
from prometheus_flask_exporter import PrometheusMetrics

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("notes-service")

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "port": int(os.environ.get("DB_PORT", "5432")),
    "dbname": os.environ.get("DB_NAME", "notesdb"),
    "user": os.environ.get("DB_USER", "notes"),
    "password": os.environ.get("DB_PASSWORD", "notes123"),
    "connect_timeout": 5,
}
STATS_URL = os.environ.get("STATS_URL", "http://localhost:5002")
MAX_NOTE_LENGTH = 200

app = Flask(__name__)
metrics = PrometheusMetrics(app, excluded_paths=["/metrics", "/health"])
metrics.info("notes_service_info", "Notes Service information", version=os.environ.get("APP_VERSION", "1.0"))


# ---------- database access ----------

def get_connection():
    return psycopg2.connect(**DB_CONFIG)


def init_db(retries=20, delay=3):
    """Create the notes table, waiting for the database to become available."""
    for attempt in range(1, retries + 1):
        try:
            conn = get_connection()
            with conn, conn.cursor() as cur:
                cur.execute(
                    "CREATE TABLE IF NOT EXISTS notes ("
                    "id SERIAL PRIMARY KEY, "
                    "text VARCHAR(200) NOT NULL, "
                    "created_at TIMESTAMP DEFAULT NOW())"
                )
            conn.close()
            log.info("Database is ready")
            return
        except psycopg2.OperationalError:
            log.warning("Database not ready (attempt %s/%s)", attempt, retries)
            time.sleep(delay)
    raise RuntimeError("Could not connect to the database")


def fetch_notes():
    conn = get_connection()
    with conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute("SELECT id, text, created_at FROM notes ORDER BY id DESC")
        rows = cur.fetchall()
    conn.close()
    return [
        {"id": r["id"], "text": r["text"], "created_at": r["created_at"].isoformat()}
        for r in rows
    ]


def insert_note(text):
    conn = get_connection()
    with conn, conn.cursor() as cur:
        cur.execute("INSERT INTO notes (text) VALUES (%s) RETURNING id", (text,))
        note_id = cur.fetchone()[0]
    conn.close()
    return note_id


def remove_note(note_id):
    conn = get_connection()
    with conn, conn.cursor() as cur:
        cur.execute("DELETE FROM notes WHERE id = %s", (note_id,))
        deleted = cur.rowcount
    conn.close()
    return deleted > 0


def database_ok():
    try:
        conn = get_connection()
        with conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
        conn.close()
        return True
    except psycopg2.Error:
        return False


# ---------- communication with the Stats Service ----------

def notify_stats(event_type):
    """Report an activity event to the Stats Service (best effort)."""
    try:
        requests.post(f"{STATS_URL}/api/events", json={"type": event_type}, timeout=2)
        return True
    except requests.RequestException as exc:
        log.warning("Could not notify Stats Service: %s", exc)
        return False


# ---------- validation ----------

def validate_note(payload):
    """Return (clean_text, error_message)."""
    if not isinstance(payload, dict):
        return None, "Request body must be a JSON object"
    text = str(payload.get("text", "")).strip()
    if not text:
        return None, "Note text is required"
    if len(text) > MAX_NOTE_LENGTH:
        return None, f"Note text must be at most {MAX_NOTE_LENGTH} characters"
    return text, None


# ---------- routes ----------

@app.route("/api/notes", methods=["GET"])
def list_notes():
    return jsonify(fetch_notes())


@app.route("/api/notes", methods=["POST"])
def create_note():
    text, error = validate_note(request.get_json(silent=True))
    if error:
        return jsonify(error=error), 400
    note_id = insert_note(text)
    notify_stats("note_created")
    return jsonify(id=note_id, text=text), 201


@app.route("/api/notes/<int:note_id>", methods=["DELETE"])
def delete_note(note_id):
    if not remove_note(note_id):
        return jsonify(error="Note not found"), 404
    notify_stats("note_deleted")
    return jsonify(deleted=note_id)


@app.route("/health")
def health():
    if database_ok():
        return jsonify(service="notes-service", status="ok", database="connected")
    return jsonify(service="notes-service", status="error", database="unreachable"), 503


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5001)
