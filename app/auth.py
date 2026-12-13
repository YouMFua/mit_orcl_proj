"""API key check.

Keys are never stored in plain text: the database keeps only their SHA-256
hash, so a leaked database does not leak working keys.
"""
import hashlib
import secrets

from fastapi import HTTPException, Request, Response, Security
from fastapi.security import APIKeyHeader

from app import db, ratelimit


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def create_key(name: str) -> str:
    """Make a new key, store its hash, return the key itself (shown only once)."""
    key = "pr_" + secrets.token_urlsafe(24)
    with db.connect() as conn:
        conn.execute("INSERT INTO api_keys (name, key_hash) VALUES (?, ?)", (name, hash_key(key)))
    return key


# Declared as a security scheme so /docs shows an "Authorize" button.
# auto_error=False: we raise our own 401 instead of FastAPI's default 403.
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def find_keys(which: str) -> list[dict]:
    """Keys matching an id ("3") or a name ("friend")."""
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT id, name, created_at, revoked_at FROM api_keys WHERE id = ? OR name = ?",
            (int(which) if which.isdigit() else -1, which),
        ).fetchall()
    return [dict(r) for r in rows]


def set_revoked(key_id: int, revoked: bool) -> None:
    with db.connect() as conn:
        conn.execute(
            "UPDATE api_keys SET revoked_at = CASE WHEN ? THEN datetime('now') END WHERE id = ?",
            (revoked, key_id),
        )


def require_key(
    request: Request,
    response: Response,
    x_api_key: str | None = Security(api_key_header),
) -> dict:
    """FastAPI dependency: 401 unless X-API-Key matches a stored key,
    403 if that key was revoked, 429 if it went over its rate limit.

    It also notes the key on request.state, so the request log can say who called.
    """
    if not x_api_key:
        raise HTTPException(401, "Missing X-API-Key header")
    with db.connect() as conn:
        row = conn.execute(
            "SELECT id, name, revoked_at FROM api_keys WHERE key_hash = ?", (hash_key(x_api_key),)
        ).fetchone()
    if row is None:
        raise HTTPException(401, "Invalid API key")
    if row["revoked_at"]:
        # a real key that was banned: 403 (we know who you are, you may not), not 401
        raise HTTPException(403, "This API key has been revoked")
    key = {"id": row["id"], "name": row["name"]}
    request.state.key = key

    allowed, remaining, retry_after = ratelimit.check(key["id"])
    headers = {"X-RateLimit-Limit": str(ratelimit.LIMIT), "X-RateLimit-Remaining": str(remaining)}
    if not allowed:
        raise HTTPException(
            429,
            f"Rate limit: {ratelimit.LIMIT} requests per {ratelimit.WINDOW} s. Try again in {retry_after} s.",
            headers={**headers, "Retry-After": str(retry_after)},
        )
    response.headers.update(headers)
    return key
