"""Shared test setup: a throwaway database and fake sources, so tests never hit the network."""
import pytest
from fastapi.testclient import TestClient

from app import auth, db, pool, ratelimit
from app.sources import SourceUnavailable, arxiv, openalex


def make_paper(i: int, cats=("cs.LG",), day=10, source="arxiv") -> dict:
    return {
        "source": source, "id": f"2612.{i:05d}v1" if source == "arxiv" else f"W{i}", "title": f"Paper {i}", "authors": ["A. Author"],
        "summary": "Abstract.", "published": f"2026-12-{day:02d}T00:00:00Z", "categories": list(cats),
        "url": f"http://arxiv.org/abs/2612.{i:05d}v1", "pdf_url": None,
    }


class FakeArxiv:
    """Stands in for arXiv: counts calls and can pretend to be down."""

    def __init__(self):
        self.calls = 0
        self.down = False

    async def fetch_spread(self, topic, days):
        self.calls += 1
        if self.down:
            raise SourceUnavailable("arXiv answered HTTP 429")
        return [make_paper(i, day=1 + i % 9) for i in range(30)]

    async def get(self, paper_id):
        self.calls += 1
        if self.down:
            raise SourceUnavailable("arXiv answered HTTP 429")
        return make_paper(int(paper_id[5:10])) if paper_id.startswith("2612.") else None


class FakeOpenAlex:
    def __init__(self):
        self.calls = 0
        self.down = False

    def _check(self):
        self.calls += 1
        if self.down:
            raise SourceUnavailable("OpenAlex answered HTTP 503")

    async def fetch_spread(self, topic, days):
        self._check()
        return [make_paper(i, source="openalex") for i in range(20)]

    async def search(self, q, topic, days, limit):
        self._check()
        return [make_paper(i, source="openalex") | {"title": f"{q} result {i}"} for i in range(limit)]

    async def get(self, paper_id):
        self._check()
        return make_paper(int(paper_id[1:]), source="openalex") if paper_id[1:].isdigit() else None


@pytest.fixture
def fake_openalex(monkeypatch):
    fake = FakeOpenAlex()
    for name in ("fetch_spread", "search", "get"):
        monkeypatch.setattr(openalex, name, getattr(fake, name))
    return fake


@pytest.fixture
def fake_arxiv(monkeypatch):
    fake = FakeArxiv()
    monkeypatch.setattr(arxiv, "fetch_spread", fake.fetch_spread)
    monkeypatch.setattr(arxiv, "get", fake.get)
    return fake


@pytest.fixture
def client(tmp_path, monkeypatch, fake_arxiv, fake_openalex):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(pool, "_failed_at", {})
    monkeypatch.setattr(pool, "_locks", {})
    monkeypatch.setattr(ratelimit, "_hits", {})  # every test's database starts again at key id 1
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture
def key(client):
    return {"X-API-Key": auth.create_key("test")}
