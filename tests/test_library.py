from app import auth


def add(client, key, pid="2612.00005v1", **extra):
    return client.post("/library", headers=key, json={"source": "arxiv", "paper_id": pid, **extra})


def test_crud_roundtrip(client, key):
    r = add(client, key, note="read later", tags=["GNN", " gnn ", "hardware"])
    assert r.status_code == 201
    item = r.json()
    assert item["paper"]["title"] == "Paper 5"
    assert item["tags"] == ["gnn", "hardware"] and item["read"] is False

    assert [i["id"] for i in client.get("/library", headers=key).json()] == [item["id"]]
    assert client.get(f"/library/{item['id']}", headers=key).json()["note"] == "read later"

    r = client.patch(f"/library/{item['id']}", headers=key, json={"read": True, "note": "done"})
    assert r.json()["read"] is True and r.json()["note"] == "done" and r.json()["tags"] == ["gnn", "hardware"]

    assert client.delete(f"/library/{item['id']}", headers=key).status_code == 204
    assert client.get(f"/library/{item['id']}", headers=key).status_code == 404
    assert client.get("/library", headers=key).json() == []


def test_duplicate_is_409(client, key):
    add(client, key)
    assert add(client, key).status_code == 409


def test_unknown_paper_is_404(client, key):
    assert add(client, key, pid="nonsense").status_code == 404


def test_filters(client, key):
    a = add(client, key, pid="2612.00001v1", tags=["x"]).json()
    add(client, key, pid="2612.00002v1", tags=["y"])
    client.patch(f"/library/{a['id']}", headers=key, json={"read": True})
    assert [i["id"] for i in client.get("/library?tag=x", headers=key).json()] == [a["id"]]
    assert [i["id"] for i in client.get("/library?read=true", headers=key).json()] == [a["id"]]
    assert len(client.get("/library?read=false", headers=key).json()) == 1


def test_keys_cannot_see_each_other(client, key):
    item = add(client, key).json()
    other = {"X-API-Key": auth.create_key("other")}
    assert client.get("/library", headers=other).json() == []
    assert client.get(f"/library/{item['id']}", headers=other).status_code == 404
    assert client.patch(f"/library/{item['id']}", headers=other, json={"note": "x"}).status_code == 404
    assert client.delete(f"/library/{item['id']}", headers=other).status_code == 404


def test_validation(client, key):
    assert client.post("/library", headers=key, json={}).status_code == 422
    assert client.post("/library", json={"paper_id": "2612.00001v1"}).status_code == 401
