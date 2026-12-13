"""OpenAlex client: https://docs.openalex.org

OpenAlex indexes almost all published research (journals, conferences and
arXiv too) and returns JSON. Used for keyword search, lookups by id, and
as the fallback pool source when arXiv is unavailable.

Without a key every IP gets a small shared daily budget. A free key
(https://openalex.org/settings/api) goes in the OPENALEX_API_KEY env var.
"""
import asyncio
import os
import random
from datetime import date, timedelta

import httpx

from app.sources import SourceUnavailable
from app.topics import TOPICS

NAME = "openalex"
API_URL = "https://api.openalex.org"
TIMEOUT = 20  # seconds
FIELDS = ("id,doi,title,publication_date,authorships,primary_location,"
          "best_oa_location,primary_topic,abstract_inverted_index")


async def _fetch(path: str, params: dict) -> dict | None:
    """GET a JSON document; None for 404, SourceUnavailable for any other failure."""
    params = {**params, "select": FIELDS}
    if os.environ.get("OPENALEX_API_KEY"):
        params["api_key"] = os.environ["OPENALEX_API_KEY"]
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            r = await asyncio.wait_for(client.get(API_URL + path, params=params), TIMEOUT)
    except asyncio.TimeoutError as e:
        raise SourceUnavailable(f"OpenAlex did not answer within {TIMEOUT} s") from e
    except httpx.HTTPError as e:
        raise SourceUnavailable(f"OpenAlex unreachable ({e.__class__.__name__})") from e
    if r.status_code == 404:
        return None
    if r.status_code != 200:
        raise SourceUnavailable(f"OpenAlex answered HTTP {r.status_code}")
    try:
        return r.json()
    except ValueError as e:
        raise SourceUnavailable("OpenAlex sent a response that is not valid JSON") from e


def _abstract(inverted: dict | None) -> str:
    """OpenAlex stores abstracts as {word: [positions]}; put the words back in order."""
    if not inverted:
        return ""
    words = {pos: word for word, positions in inverted.items() for pos in positions}
    return " ".join(words[i] for i in sorted(words))


def _parse(work: dict) -> dict:
    location = work.get("primary_location") or {}
    oa = work.get("best_oa_location") or {}
    topic = work.get("primary_topic") or {}
    categories = [x["display_name"] for x in (topic.get("subfield"), topic) if x]
    return {
        "source": NAME,
        "id": work["id"].rsplit("/", 1)[-1],  # https://openalex.org/W123 -> W123
        "title": work.get("title") or "(untitled)",
        "authors": [a["author"]["display_name"] for a in work.get("authorships", [])],
        "summary": _abstract(work.get("abstract_inverted_index")),
        "published": f"{work['publication_date']}T00:00:00Z" if work.get("publication_date") else "",
        "categories": categories,
        "url": work.get("doi") or location.get("landing_page_url") or work["id"],
        "pdf_url": oa.get("pdf_url") or location.get("pdf_url"),
    }


def _filter(topic: str | None, days: int) -> str:
    # OpenAlex has papers "published" in the future (journal issue dates), so cap at today
    today = date.today()
    parts = [f"from_publication_date:{today - timedelta(days=days)}", f"to_publication_date:{today}"]
    if topic:
        parts.append(TOPICS[topic]["openalex"])
    return ",".join(parts)


async def search(query: str, topic: str | None = None, days: int = 30, limit: int = 10) -> list[dict]:
    """Papers matching `query` in title, abstract or full text, best matches first."""
    data = await _fetch("/works", {"search": query, "filter": _filter(topic, days), "per_page": limit})
    return [_parse(w) for w in data["results"]] if data else []


async def fetch_spread(topic: str, days: int) -> list[dict]:
    """A random sample of up to 200 papers from the window (OpenAlex can sample itself)."""
    data = await _fetch("/works", {
        "filter": _filter(topic, days) + ",has_abstract:true", "sample": 200, "per_page": 200, "seed": random.randrange(10**6),
    })
    return [_parse(w) for w in data["results"]] if data else []


async def get(paper_id: str) -> dict | None:
    """One work by OpenAlex id (W...), or None if there is no such work."""
    if not paper_id.startswith("W") or not paper_id[1:].isdigit():
        return None
    data = await _fetch(f"/works/{paper_id}", {})
    return _parse(data) if data else None
