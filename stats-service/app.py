"""Stats Service: records activity events and computes statistics about the notes.

The statistics include a word-frequency analysis plus a configurable
CPU-intensive checksum step (ANALYSIS_ROUNDS). The checksum is deliberately
heavy so that the Horizontal Pod Autoscaler can be demonstrated under load.
"""

import hashlib
import logging
import os
import re
import time
from collections import Counter

import psycopg2
from flask import Flask, jsonify, request
from prometheus_flask_exporter import PrometheusMetrics

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("stats-service")

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "port": int(os.environ.get("DB_PORT", "5432")),
    "dbname": os.environ.get("DB_NAME", "notesdb"),
    "user": os.environ.get("DB_USER", "notes"),
    "password": os.environ.get("DB_PASSWORD", "notes123"),
    "connect_timeout": 5,
}
ANALYSIS_ROUNDS = int(os.environ.get("ANALYSIS_ROUNDS", "150000"))
ALLOWED_EVENTS = {"note_created", "note_deleted"}
STOP_WORDS = {"a", "an", "the", "and", "or", "to", "of", "in", "on", "for", "is", "it", "at", "with"}

app = Flask(__name__)
metrics = PrometheusMetrics(app, excluded_paths=["/metrics", "/health"])
metrics.info("stats_service_info", "Stats Service information", version=os.environ.get("APP_VERSION", "1.0"))


# ---------- database access ----------

def get_connection():
    return psycopg2.connect(**DB_CONFIG)


def init_db(retries=20, delay=3):
    """Create the events table, waiting for the database to become available."""
    for attempt in range(1, retries + 1):
        try:
            conn = get_connection()
            with conn, conn.cursor() as cur:
                cur.execute(
                    "CREATE TABLE IF NOT EXISTS events ("
                    "id SERIAL PRIMARY KEY, "
                    "type VARCHAR(50) NOT NULL, "
                    "created_at TIMESTAMP DEFAULT NOW())"
                )
            conn.close()
            log.info("Database is ready")
            return
        except psycopg2.OperationalError:
            log.warning("Database not ready (attempt %s/%s)", attempt, retries)
            time.sleep(delay)
    raise RuntimeError("Could not connect to the database")


def save_event(event_type):
    conn = get_connection()
    with conn, conn.cursor() as cur:
        cur.execute("INSERT INTO events (type) VALUES (%s)", (event_type,))
    conn.close()


def load_data():
    """Return (list of note texts, {event_type: count})."""
    conn = get_connection()
    texts, events = [], {}
    with conn, conn.cursor() as cur:
        try:
            cur.execute("SELECT text FROM notes")
            texts = [row[0] for row in cur.fetchall()]
        except psycopg2.errors.UndefinedTable:
            conn.rollback()  # the Notes Service has not created its table yet
        cur.execute("SELECT type, COUNT(*) FROM events GROUP BY type")
        events = {row[0]: row[1] for row in cur.fetchall()}
    conn.close()
    return texts, events


def database_ok():
    try:
        conn = get_connection()
        with conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
        conn.close()
        return True
    except psycopg2.Error:
        return False


# ---------- statistics ----------

def top_words(texts, limit=5):
    words = []
    for text in texts:
        words += [w for w in re.findall(r"[a-z']+", text.lower()) if w not in STOP_WORDS]
    return [{"word": w, "count": c} for w, c in Counter(words).most_common(limit)]


def content_checksum(texts, rounds):
    """CPU-intensive repeated hashing of all note text (used to create load)."""
    digest = "\n".join(texts).encode()
    for _ in range(rounds):
        digest = hashlib.sha256(digest).digest()
    return digest.hex()[:16]


def build_stats(texts, events, rounds=ANALYSIS_ROUNDS):
    total_chars = sum(len(t) for t in texts)
    return {
        "total_notes": len(texts),
        "notes_created": events.get("note_created", 0),
        "notes_deleted": events.get("note_deleted", 0),
        "average_length": round(total_chars / len(texts), 1) if texts else 0,
        "top_words": top_words(texts),
        "checksum": content_checksum(texts, rounds),
    }


# ---------- routes ----------

@app.route("/api/events", methods=["POST"])
def record_event():
    payload = request.get_json(silent=True) or {}
    event_type = payload.get("type")
    if event_type not in ALLOWED_EVENTS:
        return jsonify(error=f"Unknown event type: {event_type}"), 400
    save_event(event_type)
    return jsonify(recorded=event_type), 201


@app.route("/api/stats", methods=["GET"])
def get_stats():
    texts, events = load_data()
    return jsonify(build_stats(texts, events))


@app.route("/health")
def health():
    if database_ok():
        return jsonify(service="stats-service", status="ok", database="connected")
    return jsonify(service="stats-service", status="error", database="unreachable"), 503


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5002)
