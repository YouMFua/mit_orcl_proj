"""PaperRoulette API: random and searchable STEM papers from free science APIs."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from app import __version__, db, pool, requestlog
from app.routes import account as account_routes, follows as follows_routes, library as library_routes, papers as papers_routes
from app.sources import SourceUnavailable
from app.version import git_commit


# uvicorn sets up logging before importing us, so basicConfig alone would do
# nothing under it; setting our logger's level explicitly works in both cases
logging.basicConfig(format="%(levelname)s:     %(name)s: %(message)s")
logging.getLogger("paperroulette").setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init()
    requestlog.prune()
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
app.middleware("http")(requestlog.middleware)
# added last = runs first, so CORS headers are on every response, even logged errors
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["X-API-Key", "Content-Type"],
)



@app.exception_handler(SourceUnavailable)
async def source_unavailable(_request: Request, e: SourceUnavailable):
    """Any endpoint whose external source fails answers 503 with the reason."""
    return JSONResponse(status_code=503, content={"detail": f"{e}. Try again in a minute."})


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


app.include_router(account_routes.router)
app.include_router(papers_routes.router)
app.include_router(library_routes.router)
app.include_router(follows_routes.router)
