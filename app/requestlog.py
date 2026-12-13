"""Request log: who (which key) called which endpoint, when, and what happened.

A middleware wraps every request. After the endpoint has run it reads the
key that require_key put on request.state (none for public endpoints or
rejected keys) and writes one row to the request_log table, plus a line
to the console. The key itself is never logged, only its id and name.
"""
import logging
import time
from datetime import datetime, timedelta, timezone

from fastapi import Request

from app import db

KEEP_DAYS = 30
SKIP_PATHS = {"/favicon.ico"}

log = logging.getLogger("paperroulette.requests")


def client_ip(request: Request) -> str | None:
    # behind Nginx the real address is in X-Real-IP (set in our site config)
    return request.headers.get("x-real-ip") or (request.client.host if request.client else None)


def write(request: Request, status: int, started: float) -> None:
    key = getattr(request.state, "key", None)
    duration_ms = int((time.perf_counter() - started) * 1000)
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO request_log (at, key_id, method, path, query, status, duration_ms, client_ip)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (datetime.now(timezone.utc).isoformat(timespec="milliseconds"), key["id"] if key else None,
             request.method, request.url.path, request.url.query, status, duration_ms, client_ip(request)),
        )
    who = f"key {key['id']} ({key['name']})" if key else "no key"
    log.info("%s %s %s -> %s in %d ms", who, request.method, request.url.path, status, duration_ms)


async def middleware(request: Request, call_next):
    if request.method == "OPTIONS" or request.url.path in SKIP_PATHS:  # CORS preflights carry no key
        return await call_next(request)
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        write(request, 500, started)
        raise
    write(request, response.status_code, started)
    return response


def prune() -> None:
    """Drop rows older than KEEP_DAYS, so the table doesn't grow forever."""
    with db.connect() as conn:
        cutoff = datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)
        conn.execute("DELETE FROM request_log WHERE at < ?", (cutoff.isoformat(timespec="milliseconds"),))
