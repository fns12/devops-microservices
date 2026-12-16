"""Gunicorn entry point: prepares the database, then serves the app."""

from app import app, init_db

init_db()

__all__ = ["app"]
