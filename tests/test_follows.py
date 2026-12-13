from app import auth


def test_follow_list_unfollow(client, key):
    assert client.post("/follows", headers=key, json={"topic": "ai"}).status_code == 201
    assert client.post("/follows", headers=key, json={"topic": "systems"}).status_code == 201
    assert [f["topic"] for f in client.get("/follows", headers=key).json()] == ["ai", "systems"]
    assert client.delete("/follows/ai", headers=key).status_code == 204
    assert [f["topic"] for f in client.get("/follows", headers=key).json()] == ["systems"]


def test_follow_errors(client, key):
    client.post("/follows", headers=key, json={"topic": "ai"})
    assert client.post("/follows", headers=key, json={"topic": "ai"}).status_code == 409
    assert client.post("/follows", headers=key, json={"topic": "poetry"}).status_code == 422
    assert client.delete("/follows/networks", headers=key).status_code == 404


def test_feed_merges_and_sorts(client, key):
    for t in ("ai", "systems"):
        client.post("/follows", headers=key, json={"topic": t})
    body = client.get("/feed?limit=10", headers=key).json()
    dates = [p["published"] for p in body["papers"]]
    assert body["topics"] == ["ai", "systems"] and len(body["papers"]) == 10
    assert dates == sorted(dates, reverse=True)
    # the fake source returns the same papers for every topic, so each is tagged with both
    assert body["papers"][0]["topics"] == ["ai", "systems"]


def test_feed_empty_without_follows(client, key):
    assert client.get("/feed", headers=key).json() == {"topics": [], "papers": [], "unavailable": []}


def test_feed_survives_sources_down(client, key, fake_arxiv, fake_openalex):
    client.post("/follows", headers=key, json={"topic": "quantum"})
    fake_arxiv.down = fake_openalex.down = True
    body = client.get("/feed", headers=key).json()
    assert body["papers"] == [] and body["unavailable"][0]["topic"] == "quantum"


def test_follows_are_per_key(client, key):
    client.post("/follows", headers=key, json={"topic": "ai"})
    other = {"X-API-Key": auth.create_key("other")}
    assert client.get("/follows", headers=other).json() == []
