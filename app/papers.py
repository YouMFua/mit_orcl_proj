"""Find a paper by source and id: local cache first, then the source itself."""
import json

from app import db
from app.sources import arxiv, openalex

SOURCES = {"arxiv": arxiv, "openalex": openalex}


def remember(papers: list[dict]) -> None:
    """Store papers we have seen (from pools and searches) for later lookups."""
    with db.connect() as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO papers (source, id, data) VALUES (?, ?, ?)",
            [(p["source"], p["id"], json.dumps(p, ensure_ascii=False)) for p in papers],
        )


def cached(source: str, paper_id: str) -> dict | None:
    with db.connect() as conn:
        row = conn.execute("SELECT data FROM papers WHERE source = ? AND id = ?", (source, paper_id)).fetchone()
    return json.loads(row["data"]) if row else None


async def get(source: str, paper_id: str) -> dict | None:
    """The paper, or None if the source has no such id. Raises SourceUnavailable."""
    paper = cached(source, paper_id)
    if paper is None:
        paper = await SOURCES[source].get(paper_id)
        if paper is not None:
            remember([paper])
    return paper
