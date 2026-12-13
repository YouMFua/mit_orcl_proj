"""API key check.

Keys are never stored in plain text: the database keeps only their SHA-256
hash, so a leaked database does not leak working keys.
"""
import hashlib
import secrets

from fastapi import Header, HTTPException

from app import db


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def create_key(name: str) -> str:
    """Make a new key, store its hash, return the key itself (shown only once)."""
    key = "pr_" + secrets.token_urlsafe(24)
    with db.connect() as conn:
        conn.execute("INSERT INTO api_keys (name, key_hash) VALUES (?, ?)", (name, hash_key(key)))
    return key


def require_key(x_api_key: str | None = Header(default=None)) -> dict:
    """FastAPI dependency: 401 unless X-API-Key matches a stored key."""
    if not x_api_key:
        raise HTTPException(401, "Missing X-API-Key header")
    with db.connect() as conn:
        row = conn.execute(
            "SELECT id, name FROM api_keys WHERE key_hash = ?", (hash_key(x_api_key),)
        ).fetchone()
    if row is None:
        raise HTTPException(401, "Invalid API key")
    return dict(row)
