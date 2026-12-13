"""PaperRoulette API: random and searchable STEM papers from free science APIs."""
from fastapi import FastAPI

from app import __version__
from app.version import git_commit

app = FastAPI(
    title="PaperRoulette API",
    version=__version__,
    description="Random and searchable computer engineering and science papers.",
)


@app.get("/health", tags=["service"])
def health():
    """Liveness check: returns ok if the process is up."""
    return {"status": "ok"}


@app.get("/version", tags=["service"])
def version():
    """App version (set by hand) and git commit (detected automatically)."""
    return {"version": __version__, "commit": git_commit()}
