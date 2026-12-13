"""Per-key rate limit: at most LIMIT requests in any WINDOW seconds.

Sliding window: for each key we keep the times of its recent requests.
A new request first drops times older than WINDOW; if LIMIT are still
left, it is refused with 429 and a Retry-After saying when the oldest
one expires.

Kept in memory: simple and fast, and fine for one server process. It
resets on restart, and with several worker processes each would count
separately (then it would have to move to SQLite or Redis).
"""
import os
import time
from collections import deque

LIMIT = int(os.environ.get("RATE_LIMIT", "60"))  # requests ...
WINDOW = int(os.environ.get("RATE_WINDOW", "60"))  # ... per this many seconds

_hits: dict[int, deque[float]] = {}


def check(key_id: int) -> tuple[bool, int, int]:
    """Count one request for key_id.

    Returns (allowed, remaining, retry_after_seconds).
    """
    now = time.monotonic()
    hits = _hits.setdefault(key_id, deque())
    while hits and now - hits[0] >= WINDOW:
        hits.popleft()
    if len(hits) >= LIMIT:
        retry_after = int(WINDOW - (now - hits[0])) + 1
        return False, 0, retry_after
    hits.append(now)
    return True, LIMIT - len(hits), 0


def status(key_id: int) -> dict:
    """Current numbers for a key, without counting a request."""
    now = time.monotonic()
    used = sum(1 for t in _hits.get(key_id, ()) if now - t < WINDOW)
    return {"limit": LIMIT, "window_seconds": WINDOW, "used": used, "remaining": max(LIMIT - used, 0)}
