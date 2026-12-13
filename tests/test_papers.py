from app import db


def test_topics(client, key):
    names = [t["topic"] for t in client.get("/topics", headers=key).json()]
    assert "cs" in names and "security" in names


def test_papers_need_key(client):
    assert client.get("/papers/random").status_code == 401
    assert client.get("/topics").status_code == 401


def test_random_uses_pool(client, key, fake_arxiv):
    r = client.get("/papers/random?topic=ai", headers=key)
    calls_after_first = fake_arxiv.calls
    for _ in range(5):
        r = client.get("/papers/random?topic=ai", headers=key)
        assert r.status_code == 200 and r.json()["paper"]["id"].startswith("2612.")
    assert fake_arxiv.calls == calls_after_first  # later picks come from the pool
    assert r.json()["pool"]["size"] == 30


def test_bad_params(client, key):
    assert client.get("/papers/random?topic=poetry", headers=key).status_code == 422
    assert client.get("/papers/random?days=99", headers=key).status_code == 422


def test_no_pool_and_source_down_is_503(client, key, fake_arxiv):
    fake_arxiv.down = True
    r = client.get("/papers/random?topic=quantum", headers=key)
    assert r.status_code == 503 and "429" in r.json()["detail"]


def test_old_pool_is_served_when_source_down(client, key, fake_arxiv):
    client.get("/papers/random?topic=ai", headers=key)
    with db.connect() as conn:
        conn.execute("UPDATE paper_pool SET fetched_at = fetched_at - 7200")
    fake_arxiv.down = True
    r = client.get("/papers/random?topic=ai", headers=key)
    assert r.status_code == 200 and r.json()["pool"]["age_seconds"] >= 7200


def test_latest_is_sorted_and_limited(client, key):
    papers = client.get("/papers/latest?topic=ai&limit=5", headers=key).json()["papers"]
    dates = [p["published"] for p in papers]
    assert len(papers) == 5 and dates == sorted(dates, reverse=True)


def test_paper_by_id_from_cache(client, key, fake_arxiv):
    pid = client.get("/papers/random?topic=ai", headers=key).json()["paper"]["id"]
    calls = fake_arxiv.calls
    assert client.get(f"/papers/arxiv/{pid}", headers=key).json()["id"] == pid
    assert fake_arxiv.calls == calls  # came from the cache


def test_paper_by_id_from_source_and_404(client, key):
    assert client.get("/papers/arxiv/2612.00777v1", headers=key).json()["title"] == "Paper 777"
    assert client.get("/papers/arxiv/nonsense", headers=key).status_code == 404
    assert client.get("/papers/nowhere/1", headers=key).status_code == 422
