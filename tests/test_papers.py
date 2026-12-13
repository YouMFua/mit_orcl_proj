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


def test_arxiv_down_falls_back_to_openalex(client, key, fake_arxiv):
    fake_arxiv.down = True
    r = client.get("/papers/random?topic=quantum", headers=key)
    assert r.status_code == 200 and r.json()["pool"]["source"] == "openalex"


def test_all_sources_down_is_503(client, key, fake_arxiv, fake_openalex):
    fake_arxiv.down = fake_openalex.down = True
    r = client.get("/papers/random?topic=quantum", headers=key)
    assert r.status_code == 503
    assert "429" in r.json()["detail"] and "503" in r.json()["detail"]


def test_failed_source_is_left_alone_for_a_while(client, key, fake_arxiv):
    fake_arxiv.down = True
    client.get("/papers/random?topic=quantum", headers=key)
    calls = fake_arxiv.calls
    client.get("/papers/random?topic=networks", headers=key)  # another topic, same source
    assert fake_arxiv.calls == calls


def test_old_pool_is_served_when_sources_down(client, key, fake_arxiv, fake_openalex):
    client.get("/papers/random?topic=ai", headers=key)
    with db.connect() as conn:
        conn.execute("UPDATE paper_pool SET fetched_at = fetched_at - 7200")
    fake_arxiv.down = fake_openalex.down = True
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


def test_search(client, key):
    r = client.get("/papers/search?q=fpga&topic=systems&limit=3", headers=key).json()
    assert r["count"] == 3 and r["papers"][0]["title"] == "fpga result 0"


def test_search_results_are_cached_for_lookup(client, key, fake_openalex):
    pid = client.get("/papers/search?q=fpga", headers=key).json()["papers"][0]["id"]
    calls = fake_openalex.calls
    assert client.get(f"/papers/openalex/{pid}", headers=key).status_code == 200
    assert fake_openalex.calls == calls


def test_search_validation(client, key):
    assert client.get("/papers/search", headers=key).status_code == 422
    assert client.get("/papers/search?q=x", headers=key).status_code == 422
