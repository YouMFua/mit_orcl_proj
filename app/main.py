"""PaperRoulette API: random and searchable STEM papers from free science APIs."""
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app import __version__, db, pool
from app.auth import require_key
from app.sources import arxiv
from app.version import git_commit


logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # it logs every request at INFO


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init()
    # fill the default pool (what the web page asks for first) in the background
    pool.refresh_in_background("cs", 7)
    yield


app = FastAPI(
    title="PaperRoulette API",
    version=__version__,
    description="Random and searchable computer engineering and science papers.",
    lifespan=lifespan,
)

# The web page lives on another origin (the main domain, or another port
# locally), so the browser needs CORS headers to let it call the API.
# Safe to allow any origin: every request still needs a valid X-API-Key.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["X-API-Key", "Content-Type"],
)


# ---------- service endpoints: public, no key ----------

@app.get("/", include_in_schema=False)
def root():
    """Opening the API in a browser shows the endpoint map."""
    return RedirectResponse("/docs")


@app.get("/health", tags=["service"])
def health():
    """Liveness check: returns ok if the process is up."""
    return {"status": "ok"}


@app.get("/version", tags=["service"])
def version():
    """App version (set by hand) and git commit (detected automatically)."""
    return {"version": __version__, "commit": git_commit()}


# ---------- API endpoints: X-API-Key required ----------

@app.get("/me", tags=["account"])
def me(key: dict = Depends(require_key)):
    """Which key is making the request."""
    return {"key_id": key["id"], "name": key["name"]}


@app.get("/papers/random", tags=["papers"])
async def random_paper(
    topic: str = Query("cs", description="one of: " + ", ".join(arxiv.TOPICS)),
    days: int = Query(7, ge=1, le=30, description="look back this many days"),
    key: dict = Depends(require_key),
):
    """A random arXiv paper submitted in the last `days` days.

    Picked from a pool of recent papers that is refreshed about once an hour
    (see app/pool.py); `pool` in the response says how old that pool is.
    """
    if topic not in arxiv.TOPICS:
        raise HTTPException(400, f"Unknown topic. Use one of: {', '.join(arxiv.TOPICS)}")
    try:
        paper, pool_info = await pool.random_paper(topic, days)
    except arxiv.SourceUnavailable as e:
        raise HTTPException(503, f"{e}. Try again in a minute.")
    if paper is None:
        raise HTTPException(404, f"No {topic} papers in the last {days} days")
    return {"paper": paper, "pool": pool_info}
