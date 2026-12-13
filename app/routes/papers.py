"""Endpoints that read papers from the external sources (through the pool and cache)."""
import random
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query

from app import papers, pool
from app.auth import require_key
from app.topics import TOPICS

router = APIRouter(tags=["papers"], dependencies=[Depends(require_key)])

# Literal makes FastAPI reject unknown values (422) and list them in /docs
Topic = Literal[tuple(TOPICS)]
Source = Literal[tuple(papers.SOURCES)]


@router.get("/topics")
def list_topics():
    """Topics you can pass as `topic`, with their arXiv categories."""
    return [{"topic": name, "label": t["label"], "arxiv_categories": t["arxiv"]} for name, t in TOPICS.items()]


@router.get("/papers/random")
async def random_paper(
    topic: Topic = "cs",
    days: int = Query(7, ge=1, le=30, description="look back this many days"),
):
    """A random paper submitted in the last `days` days.

    Picked from a pool of recent papers that is refreshed about once an hour
    (see app/pool.py); `pool` in the response says how old that pool is.
    """
    found, info = await pool.get(topic, days)
    if not found:
        raise HTTPException(404, f"No {topic} papers in the last {days} days")
    return {"paper": random.choice(found), "pool": info}


@router.get("/papers/latest")
async def latest_papers(
    topic: Topic = "cs",
    days: int = Query(7, ge=1, le=30),
    limit: int = Query(10, ge=1, le=50),
):
    """The newest papers in the pool for a topic, newest first."""
    found, info = await pool.get(topic, days)
    newest = sorted(found, key=lambda p: p["published"], reverse=True)[:limit]
    return {"papers": newest, "pool": info}


@router.get("/papers/{source}/{paper_id}")
async def get_paper(source: Source, paper_id: str = Path(examples=["2612.12701v1"])):
    """One paper by source and id. Served from the local cache when we have seen it before."""
    paper = await papers.get(source, paper_id)
    if paper is None:
        raise HTTPException(404, f"No {source} paper with id {paper_id}")
    return paper
