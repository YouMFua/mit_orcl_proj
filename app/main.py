"""PaperRoulette API: random and searchable STEM papers from free science APIs."""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from app import __version__, db
from app.auth import require_key
from app.version import git_commit


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init()
    yield


app = FastAPI(
    title="PaperRoulette API",
    version=__version__,
    description="Random and searchable computer engineering and science papers.",
    lifespan=lifespan,
)


# ---------- service endpoints: public, no key ----------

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
