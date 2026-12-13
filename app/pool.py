"""Paper pool: random picks without calling arXiv on every click.

For each (topic, days) pair the API keeps a few hundred recent papers,
fetched with arxiv.fetch_spread() and saved in SQLite. A click picks one
of them at random, so it is instant and costs arXiv nothing.

- No pool yet: fetch now; the caller waits (the only slow case).
- Pool older than POOL_TTL: answer from the old pool right away and
  refresh it in the background ("stale-while-revalidate").
- arXiv down: keep answering from the saved pool, however old. Only when
  there has never been a successful fetch does the client get a 503.
- After a failed fetch, leave arXiv alone for COOLDOWN seconds: retrying
  while it rate-limits us only makes the block last longer.
Being in SQLite, the pool survives restarts.
"""
import asyncio
import json
import logging
import time
from datetime import datetime, timezone

from app import db, papers as paper_cache
from app.sources import arxiv

POOL_TTL = 3600  # seconds before a pool counts as old and gets refreshed
COOLDOWN = 120  # seconds to leave arXiv alone after a failed fetch (it rate-limits with 429)

log = logging.getLogger("paperroulette.pool")

_locks: dict[tuple[str, int], asyncio.Lock] = {}
_tasks: set[asyncio.Task] = set()  # keep references so running refreshes aren't garbage-collected
_failed_at: dict[tuple[str, int], tuple[float, str]] = {}  # last failure time and reason


def _load(topic: str, days: int) -> tuple[list[dict], float] | None:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT papers, fetched_at FROM paper_pool WHERE topic = ? AND days = ?", (topic, days)
        ).fetchone()
    return (json.loads(row["papers"]), row["fetched_at"]) if row else None


def _save(topic: str, days: int, papers: list[dict]) -> float:
    now = time.time()
    with db.connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO paper_pool (topic, days, fetched_at, papers) VALUES (?, ?, ?, ?)",
            (topic, days, now, json.dumps(papers, ensure_ascii=False)),
        )
    paper_cache.remember(papers)
    return now


async def refresh(topic: str, days: int) -> tuple[list[dict], float]:
    """Fetch a new pool from arXiv and save it. Raises arxiv.SourceUnavailable."""
    lock = _locks.setdefault((topic, days), asyncio.Lock())
    async with lock:
        # another request may have refreshed it while we waited for the lock
        current = _load(topic, days)
        if current and time.time() - current[1] < POOL_TTL:
            return current
        failed = _failed_at.get((topic, days))
        if failed and time.monotonic() - failed[0] < COOLDOWN:
            wait = int(COOLDOWN - (time.monotonic() - failed[0]))
            raise arxiv.SourceUnavailable(f"{failed[1]}; not retrying for {wait} s")
        started = time.monotonic()
        try:
            papers = await arxiv.fetch_spread(topic, days)
        except arxiv.SourceUnavailable as e:
            _failed_at[(topic, days)] = (time.monotonic(), str(e))
            raise
        _failed_at.pop((topic, days), None)
        fetched_at = _save(topic, days, papers)
        log.info("pool %s/%sd: %d papers in %.1fs", topic, days, len(papers), time.monotonic() - started)
        return papers, fetched_at


def refresh_in_background(topic: str, days: int) -> None:
    if _locks.get((topic, days), asyncio.Lock()).locked():
        return  # a refresh is already running

    async def run():
        try:
            await refresh(topic, days)
        except arxiv.SourceUnavailable as e:
            log.warning("pool %s/%sd refresh failed, keeping old pool: %s", topic, days, e)

    task = asyncio.create_task(run())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def get(topic: str, days: int) -> tuple[list[dict], dict]:
    """All papers in the pool, plus info about the pool (size, when it was fetched)."""
    current = _load(topic, days)
    if current is None:
        current = await refresh(topic, days)
    elif time.time() - current[1] >= POOL_TTL:
        refresh_in_background(topic, days)
    papers, fetched_at = current
    info = {
        "size": len(papers),
        "fetched_at": datetime.fromtimestamp(fetched_at, timezone.utc).isoformat(timespec="seconds"),
        "age_seconds": int(time.time() - fetched_at),
    }
    return papers, info
