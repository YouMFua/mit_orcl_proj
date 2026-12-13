"""Endpoints about the calling key itself."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query

from app import db, ratelimit
from app.auth import require_key

router = APIRouter(prefix="/me", tags=["account"])


@router.get("")
def me(key: dict = Depends(require_key)):
    """Which key is making the request."""
    return {"key_id": key["id"], "name": key["name"]}


@router.get("/usage")
def usage(
    recent: int = Query(20, ge=0, le=200, description="how many of your latest requests to list"),
    key: dict = Depends(require_key),
):
    """Your rate limit right now, request counts for the last 24 hours, and your latest requests."""
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="milliseconds")
    with db.connect() as conn:
        by_endpoint = conn.execute(
            "SELECT method, path, COUNT(*) AS count, CAST(AVG(duration_ms) AS INTEGER) AS avg_ms"
            " FROM request_log WHERE key_id = ? AND at >= ?"
            " GROUP BY method, path ORDER BY count DESC",
            (key["id"], since),
        ).fetchall()
        latest = conn.execute(
            "SELECT at, method, path, query, status, duration_ms FROM request_log"
            " WHERE key_id = ? ORDER BY id DESC LIMIT ?",
            (key["id"], recent),
        ).fetchall()
    return {
        "rate_limit": ratelimit.status(key["id"]),
        "last_24h": {
            "total": sum(r["count"] for r in by_endpoint),
            "by_endpoint": [dict(r) for r in by_endpoint],
        },
        "recent": [dict(r) for r in latest],
    }
