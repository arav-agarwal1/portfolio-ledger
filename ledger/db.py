import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = Path(__file__).with_name("schema.sql")


def connect(path):
    """Open the database, creating any missing tables. Foreign keys are off by default in SQLite."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    return conn


def run_query(conn, name, **params):
    """Run sql/<name>.sql and return its rows."""
    return conn.execute((ROOT / "sql" / f"{name}.sql").read_text(encoding="utf-8"), params).fetchall()
