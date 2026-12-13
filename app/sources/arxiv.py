"""arXiv client: https://info.arxiv.org/help/api/

arXiv has no "random" option, so a random paper takes two requests:
1. ask how many papers match (read totalResults; arXiv answers 500 to
   max_results=0, so this asks for one result and ignores it);
2. ask for one paper at a random offset (start=N).
The count is cached for a while so most requests need only step 2.

arXiv asks API users to wait 3 seconds between calls, so calls go through
a lock that keeps them at least MIN_INTERVAL apart.
"""
import asyncio
import random
from fnmatch import fnmatch
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import httpx

API_URL = "https://export.arxiv.org/api/query"
TIMEOUT = 15  # seconds
COUNT_TTL = 600  # seconds to trust a cached count
MIN_INTERVAL = 3  # seconds between calls, per arXiv's terms of use

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
    "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
}

# topic name -> arXiv categories (computer engineering and nearby STEM)
# full list: https://arxiv.org/category_taxonomy
TOPICS = {
    "cs": ["cs.*"],
    "ai": ["cs.AI", "cs.LG"],
    "security": ["cs.CR"],
    "systems": ["cs.AR", "cs.DC", "cs.OS"],
    "networks": ["cs.NI"],
    "robotics": ["cs.RO"],
    "software": ["cs.SE", "cs.PL"],
    "eess": ["eess.*"],
    "quantum": ["quant-ph"],
}
MAX_TRIES = 3  # arXiv now and then returns a paper outside the query; retry


class SourceUnavailable(Exception):
    """arXiv did not answer or answered with something we cannot use."""


_count_cache: dict[str, tuple[float, int]] = {}
_lock = asyncio.Lock()
_last_call = 0.0


def _query(topic: str, days: int) -> str:
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    fmt = "%Y%m%d%H%M"
    cats = " OR ".join(f"cat:{c}" for c in TOPICS[topic])
    return f"({cats}) AND submittedDate:[{start:{fmt}} TO {now:{fmt}}]"


def _in_topic(paper: dict, topic: str) -> bool:
    return any(fnmatch(cat, pattern) for cat in paper["categories"] for pattern in TOPICS[topic])


async def _fetch(params: dict) -> ET.Element:
    global _last_call
    async with _lock:
        wait = MIN_INTERVAL - (time.monotonic() - _last_call)
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True) as client:
                r = await client.get(API_URL, params=params)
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


async def count(topic: str, days: int) -> int:
    key = f"{topic}:{days}"
    cached = _count_cache.get(key)
    if cached and time.monotonic() - cached[0] < COUNT_TTL:
        return cached[1]
    root = await _fetch({"search_query": _query(topic, days), "max_results": 1})
    total = int(root.findtext("opensearch:totalResults", "0", NS))
    _count_cache[key] = (time.monotonic(), total)
    return total


async def random_paper(topic: str = "cs", days: int = 7) -> dict | None:
    """One random paper submitted in the last `days` days, or None if there are none."""
    total = await count(topic, days)
    if total == 0:
        return None
    for _ in range(MAX_TRIES):
        root = await _fetch({
            "search_query": _query(topic, days),
            "start": random.randrange(total),
            "max_results": 1,
            "sortBy": "submittedDate",
        })
        entry = root.find("atom:entry", NS)
        if entry is not None:
            paper = _parse_entry(entry)
            if _in_topic(paper, topic):
                return paper
    raise SourceUnavailable("arXiv kept returning papers outside the requested topic")
