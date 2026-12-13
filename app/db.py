"""SQLite storage. One file, no server to run."""
import os
import sqlite3
from pathlib import Path

# systemd sets STATE_DIRECTORY (StateDirectory=paperroulette); locally use the repo folder
DB_PATH = Path(os.environ.get("STATE_DIRECTORY", ".")) / "paperroulette.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS api_keys (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    key_hash   TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- cached arXiv papers per (topic, days), see app/pool.py
CREATE TABLE IF NOT EXISTS paper_pool (
    topic      TEXT NOT NULL,
    days       INTEGER NOT NULL,
    fetched_at REAL NOT NULL,   -- unix time
    papers     TEXT NOT NULL,   -- JSON list
    PRIMARY KEY (topic, days)
);

-- every paper we have seen, so lookups by id rarely need the source
CREATE TABLE IF NOT EXISTS papers (
    source    TEXT NOT NULL,
    id        TEXT NOT NULL,
    data      TEXT NOT NULL,   -- JSON, same shape as the API returns
    cached_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (source, id)
);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
