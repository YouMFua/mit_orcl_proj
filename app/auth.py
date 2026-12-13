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


def require_key(
    request: Request,
    response: Response,
    x_api_key: str | None = Security(api_key_header),
) -> dict:
    """FastAPI dependency: 401 unless X-API-Key matches a stored key,
    429 if that key went over its rate limit.

    It also notes the key on request.state, so the request log can say who called.
    """
    if not x_api_key:
        raise HTTPException(401, "Missing X-API-Key header")
    with db.connect() as conn:
        row = conn.execute(
            "SELECT id, name FROM api_keys WHERE key_hash = ?", (hash_key(x_api_key),)
        ).fetchone()
    if row is None:
        raise HTTPException(401, "Invalid API key")
    key = dict(row)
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
