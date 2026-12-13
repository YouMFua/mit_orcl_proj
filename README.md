# PaperRoulette

A random computer engineering or science paper from the last few days, with a tap of a button.
Also: keyword search, a personal library with notes, and a feed of the topics you follow.

- Web page: `https://dmytro-harvat.politechlinux.webuniverseua.com`
- API: `https://api.dmytro-harvat.politechlinux.webuniverseua.com` (interactive docs at `/docs`)

Papers come from two free sources:

- **arXiv** (XML API): new preprints, the main source for random and latest papers.
- **OpenAlex** (JSON API): keyword search, and the fallback source when arXiv is down or rate-limits us.

## How a request travels

```
browser ──HTTPS──▶ Nginx (api.<domain>, TLS from Let's Encrypt)
                     │ proxy_pass, adds X-Real-IP
                     ▼
                   uvicorn on 127.0.0.1:5110 ── FastAPI app
                     │  1. request log middleware (times the request)
                     │  2. X-API-Key check  ─▶ 401
                     │  3. rate limit       ─▶ 429
                     │  4. endpoint
                     ├──▶ SQLite (/var/lib/paperroulette/paperroulette.db)
                     └──▶ arXiv / OpenAlex (only when the pool or cache is missing or old)
```

The web page (`web/index.html`) is a static file Nginx serves on the main domain. It calls the API on the `api.` subdomain; CORS headers allow that.

## Endpoints

All endpoints except the service ones need an `X-API-Key` header.

### Service endpoints (public, no key)

| Method | Path | What it returns |
|---|---|---|
| GET | `/health` | `{"status": "ok"}` if the process is up |
| GET | `/version` | app version (set by hand in `app/__init__.py`) and git commit (detected automatically) |
| GET | `/docs` | interactive endpoint map (Swagger / OpenAPI); `/` redirects here |
| GET | `/openapi.json` | the same map as JSON |

### API endpoints (key required)

| Method | Path | What it does |
|---|---|---|
| GET | `/me` | which key is calling |
| GET | `/me/usage` | your rate limit now, request counts for the last 24 h, your latest requests |
| GET | `/topics` | topics you can pass as `topic` |
| GET | `/papers/random?topic=&days=` | a random paper from the last `days` days (1–30) |
| GET | `/papers/latest?topic=&days=&limit=` | the newest papers for a topic |
| GET | `/papers/search?q=&topic=&days=&limit=` | keyword search (OpenAlex) |
| GET | `/papers/{source}/{id}` | one paper, e.g. `/papers/arxiv/2612.12701v1`, `/papers/openalex/W4415306591` |
| POST | `/library` | save a paper: `{"source", "paper_id", "note"?, "tags"?}` |
| GET | `/library?tag=&read=` | your saved papers |
| GET | `/library/{id}` | one saved paper |
| PATCH | `/library/{id}` | change `note`, `tags` or `read` |
| DELETE | `/library/{id}` | remove it |
| GET | `/follows` | topics you follow |
| POST | `/follows` | follow a topic: `{"topic": "ai"}` |
| DELETE | `/follows/{topic}` | unfollow |
| GET | `/feed?days=&limit=` | newest papers from all topics you follow |

Topics: `cs`, `ai`, `security`, `systems`, `networks`, `robotics`, `software`, `eess`, `quantum`
(defined once in `app/topics.py`, with how arXiv and OpenAlex express each).

Status codes you may see: `400`/`422` bad input, `401` missing or wrong key, `403` revoked key, `404` not found,
`409` already saved / already followed, `429` rate limit, `503` external source unavailable.

## Design notes

**API keys** (`app/auth.py`, `app/keys.py`). Keys look like `pr_…` and are managed on the server
with `python -m app.keys create|list|revoke|restore`. A new key is printed once; the database
stores only its SHA-256 hash, so a leaked database does not leak working keys. A revoked key
gets `403` (a real key that may not be used), unlike a wrong or missing key, which gets `401`.

**Paper pool** (`app/pool.py`). arXiv has no "random" option and asks for 3 s between requests,
so the API does not call it on every click. For each topic it downloads about 300 papers spread
across the time window (newest, a third of the way back, two thirds back), saves them in SQLite
and picks from them. After an hour the pool is refreshed in the background while the old one keeps
answering.

**When a source is down.** arXiv fails → the pool is filled from OpenAlex. Both fail → the
old pool keeps being used, however old. Only a topic that was never fetched gets `503`.
A failed source is left alone for 2 minutes, since retrying while rate-limited makes it worse.
Every source request has a hard 25 s deadline.

**Rate limit** (`app/ratelimit.py`). Sliding window per key, 60 requests per 60 s by default
(`RATE_LIMIT`, `RATE_WINDOW`). Over the limit: `429` with `Retry-After`. Every keyed response
has `X-RateLimit-Limit` and `X-RateLimit-Remaining`. Kept in memory, which is fine for one process.

**Request log** (`app/requestlog.py`). A middleware writes one row per request to `request_log`:
time, key id, method, path, query, status, duration, client IP. The key itself is never logged.
Rows older than 30 days are deleted on startup.

**Git version** (`app/version.py`). Read once at startup: the `GIT_COMMIT` env var if set,
otherwise `git rev-parse --short HEAD`, otherwise read straight from `.git/HEAD`.

## Running locally

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m app.keys create dev
.venv\Scripts\python -m uvicorn app.main:app --port 5110
```

Then open `web/index.html` through any static server on another port (e.g.
`python -m http.server 5111 --directory web`) and paste the key at the bottom of the page.

Tests (no network needed, both sources are faked):

```powershell
.venv\Scripts\python -m pytest
```

## Deployment

The server runs a clone of this repo under systemd, behind Nginx. In short:

```bash
sudo git clone https://github.com/YouMFua/mit_orcl_proj.git /opt/paperroulette
sudo bash /opt/paperroulette/deploy/setup.sh      # once
sudo bash /opt/paperroulette/deploy/keys.sh create <name>
sudo bash /opt/paperroulette/deploy/update.sh     # after every push
```

Details, file locations and the Lab 6 `api.` hand-over: [deploy/README.md](deploy/README.md).
