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
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    revoked_at TEXT                -- set = banned: the key gets 403, its data is kept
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

-- papers a key has saved, with the user's own notes
CREATE TABLE IF NOT EXISTS library (
    id         INTEGER PRIMARY KEY,
    key_id     INTEGER NOT NULL REFERENCES api_keys(id),
    source     TEXT NOT NULL,
    paper_id   TEXT NOT NULL,
    paper      TEXT NOT NULL,          -- JSON snapshot, so the list never needs the source
    note       TEXT NOT NULL DEFAULT '',
    tags       TEXT NOT NULL DEFAULT '[]',  -- JSON list of strings
    is_read    INTEGER NOT NULL DEFAULT 0,
    added_at   TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (key_id, source, paper_id)
);

-- topics a key follows; GET /feed merges their newest papers
CREATE TABLE IF NOT EXISTS follows (
    key_id     INTEGER NOT NULL REFERENCES api_keys(id),
    topic      TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (key_id, topic)
);

-- one row per request: who (key), when, which endpoint, result (app/requestlog.py)
CREATE TABLE IF NOT EXISTS request_log (
    id          INTEGER PRIMARY KEY,
    at          TEXT NOT NULL,     -- UTC, ISO 8601 with milliseconds
    key_id      INTEGER,           -- NULL for public endpoints and rejected keys
    method      TEXT NOT NULL,
    path        TEXT NOT NULL,
    query       TEXT NOT NULL,
    status      INTEGER NOT NULL,
    duration_ms INTEGER NOT NULL,
    client_ip   TEXT
);
CREATE INDEX IF NOT EXISTS request_log_key_at ON request_log (key_id, at);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# Columns added after a table first went live. CREATE TABLE IF NOT EXISTS
# doesn't change a table that already exists, so add them here if missing.
MIGRATIONS = [
    ("api_keys", "revoked_at", "TEXT"),
]


def init() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        for table, column, sql_type in MIGRATIONS:
            existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            if column not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}")
