"""arXiv client: https://info.arxiv.org/help/api/

fetch_spread() downloads a sample of papers from a date window, spread
evenly across it (not just the newest ones), for app/pool.py to pick from.

arXiv asks API users to wait 3 seconds between calls, so calls go through
a lock that keeps them at least MIN_INTERVAL apart.
"""
import asyncio
import time
from fnmatch import fnmatch
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import httpx

from app.sources import SourceUnavailable
from app.topics import TOPICS

API_URL = "https://export.arxiv.org/api/query"
TIMEOUT = 25  # seconds for a whole request; a 100-paper batch normally takes 1-3 s
MIN_INTERVAL = 3  # seconds between calls, per arXiv's terms of use

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
    "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
}

_lock = asyncio.Lock()
_last_call = 0.0


def _query(topic: str, days: int) -> str:
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    fmt = "%Y%m%d%H%M"
    cats = " OR ".join(f"cat:{c}" for c in TOPICS[topic]["arxiv"])
    return f"({cats}) AND submittedDate:[{start:{fmt}} TO {now:{fmt}}]"


def _in_topic(paper: dict, topic: str) -> bool:
    return any(fnmatch(cat, pattern) for cat in paper["categories"] for pattern in TOPICS[topic]["arxiv"])


async def _fetch(params: dict) -> ET.Element:
    global _last_call
    async with _lock:
        wait = MIN_INTERVAL - (time.monotonic() - _last_call)
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True) as client:
                # httpx's timeout restarts with every byte; a throttled arXiv trickles its answer,
                # so wait_for puts a hard limit on the whole request
                r = await asyncio.wait_for(client.get(API_URL, params=params), TIMEOUT)
        except asyncio.TimeoutError as e:
            raise SourceUnavailable(f"arXiv did not answer within {TIMEOUT} s") from e
        except httpx.HTTPError as e:
            raise SourceUnavailable(f"arXiv unreachable ({e.__class__.__name__})") from e
        finally:
            _last_call = time.monotonic()
    if r.status_code != 200:
        raise SourceUnavailable(f"arXiv answered HTTP {r.status_code}")
    try:
        return ET.fromstring(r.content)
    except ET.ParseError as e:
        raise SourceUnavailable("arXiv sent a response that is not valid XML") from e


def _clean(el: ET.Element | None) -> str:
    """Element text with line breaks and repeated spaces collapsed."""
    return " ".join((el.text or "").split()) if el is not None else ""


def _parse_entry(entry: ET.Element) -> dict:
    def text(path: str) -> str:
        return _clean(entry.find(path, NS))

    abs_url = text("atom:id")
    pdf = entry.find("atom:link[@title='pdf']", NS)
    return {
        "source": "arxiv",
        "id": abs_url.rsplit("/abs/", 1)[-1],
        "title": text("atom:title"),
        "authors": [_clean(a) for a in entry.findall("atom:author/atom:name", NS)],
        "summary": text("atom:summary"),
        "published": text("atom:published"),
        "categories": [c.get("term") for c in entry.findall("atom:category", NS)],
        "url": abs_url,
        "pdf_url": pdf.get("href") if pdf is not None else None,
    }


async def fetch_spread(topic: str, days: int, chunks: int = 3, per_chunk: int = 100) -> list[dict]:
    """About chunks*per_chunk papers from the last `days` days, spread over the window.

    The first request (newest papers) also tells us totalResults, so the
    next ones can start at 1/3 and 2/3 of the list. arXiv now and then
    returns a paper outside the query, so each one is checked with _in_topic.
    """
    query = _query(topic, days)
    params = {"search_query": query, "max_results": per_chunk,
              "sortBy": "submittedDate", "sortOrder": "descending"}
    root = await _fetch({**params, "start": 0})
    total = int(root.findtext("opensearch:totalResults", "0", NS))
    entries = root.findall("atom:entry", NS)
    for i in range(1, chunks):
        start = total * i // chunks
        if start < per_chunk:  # window too small, first request already covered it
            break
        entries += (await _fetch({**params, "start": start})).findall("atom:entry", NS)

    papers, seen = [], set()
    for entry in entries:
        paper = _parse_entry(entry)
        if paper["id"] not in seen and _in_topic(paper, topic):
            seen.add(paper["id"])
            papers.append(paper)
    return papers


async def get(paper_id: str) -> dict | None:
    """One paper by its arXiv id (e.g. 2612.12701v1), or None if arXiv has no such paper."""
    root = await _fetch({"id_list": paper_id, "max_results": 1})
    entry = root.find("atom:entry", NS)
    # for an unknown id arXiv returns an entry without a title instead of no entry
    if entry is None or not _clean(entry.find("atom:title", NS)):
        return None
    return _parse_entry(entry)
