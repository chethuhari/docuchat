"""
database.py - SQLite connection and setup helpers for DocuChat.

We use Python's built-in sqlite3 module so all SQL queries stay clear
and easy to explain during your project viva.
"""

import os
import sqlite3
from flask import current_app, g


def get_db():
    """
    Return a SQLite connection for the current HTTP request.
    If one is already open for this request, reuse it.
    """
    if "db" not in g:
        conn = sqlite3.connect(current_app.config["DATABASE_PATH"])
        # Return rows that work like dictionaries: row["email"], row["id"], etc.
        conn.row_factory = sqlite3.Row
        # IMPORTANT: SQLite disables foreign keys by default!
        # Turning this ON ensures ON DELETE CASCADE works properly.
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
    return g.db


def close_db(exception=None):
    """Close the database connection at the end of each request."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(app):
    """
    Create the SQLite database file and all tables from schema.sql
    if they do not already exist.
    """
    db_path = app.config["DATABASE_PATH"]
    os.makedirs(os.path.dirname(db_path), exist_ok=True)

    schema_path = os.path.join(app.root_path, "schema.sql")
    with open(schema_path, "r", encoding="utf-8") as schema_file:
        schema_sql = schema_file.read()

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executescript(schema_sql)
        conn.commit()
    finally:
        conn.close()


def init_app(app):
    """Register database cleanup and ensure tables exist on startup."""
    app.teardown_appcontext(close_db)
    init_db(app)
