"""PaperRoulette API: random and searchable STEM papers from free science APIs."""
from fastapi import FastAPI

from app import __version__

app = FastAPI(
    title="PaperRoulette API",
    version=__version__,
    description="Random and searchable computer engineering and science papers.",
)


@app.get("/health", tags=["service"])
def health():
    """Liveness check: returns ok if the process is up."""
    return {"status": "ok"}
