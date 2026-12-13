"""Followed topics and the feed built from them."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel

from app import db, pool
from app.auth import require_key
from app.routes.papers import Topic
from app.sources import SourceUnavailable
from app.topics import TOPICS

router = APIRouter(tags=["follows"])


class NewFollow(BaseModel):
    topic: Topic


def _followed(key_id: int) -> list[str]:
    with db.connect() as conn:
        rows = conn.execute("SELECT topic FROM follows WHERE key_id = ? ORDER BY created_at, topic", (key_id,))
        return [r["topic"] for r in rows]


@router.get("/follows")
def list_follows(key: dict = Depends(require_key)):
    """Topics you follow."""
    return [{"topic": t, "label": TOPICS[t]["label"]} for t in _followed(key["id"])]


@router.post("/follows", status_code=201)
def follow(body: NewFollow, key: dict = Depends(require_key)):
    """Start following a topic; its papers will show up in GET /feed."""
    try:
        with db.connect() as conn:
            conn.execute("INSERT INTO follows (key_id, topic) VALUES (?, ?)", (key["id"], body.topic))
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"You already follow {body.topic}")
    return {"topic": body.topic, "label": TOPICS[body.topic]["label"]}


@router.delete("/follows/{topic}", status_code=204)
def unfollow(topic: Topic, key: dict = Depends(require_key)):
    """Stop following a topic."""
    with db.connect() as conn:
        cur = conn.execute("DELETE FROM follows WHERE key_id = ? AND topic = ?", (key["id"], topic))
    if cur.rowcount == 0:
        raise HTTPException(404, f"You don't follow {topic}")
    return Response(status_code=204)


@router.get("/feed")
async def feed(
    days: int = Query(7, ge=1, le=30),
    limit: int = Query(20, ge=1, le=100),
    key: dict = Depends(require_key),
):
    """Newest papers from all the topics you follow, merged and newest first.

    A topic whose sources are down is listed in `unavailable` instead of
    failing the whole feed.
    """
    topics = _followed(key["id"])
    merged: dict[tuple[str, str], dict] = {}
    unavailable = []
    for topic in topics:
        try:
            found, _info = await pool.get(topic, days)
        except SourceUnavailable as e:
            unavailable.append({"topic": topic, "reason": str(e)})
            continue
        for p in found:
            entry = merged.setdefault((p["source"], p["id"]), {**p, "topics": []})
            entry["topics"].append(topic)  # a paper can belong to several followed topics
    newest = sorted(merged.values(), key=lambda p: p["published"], reverse=True)[:limit]
    return {"topics": topics, "papers": newest, "unavailable": unavailable}
