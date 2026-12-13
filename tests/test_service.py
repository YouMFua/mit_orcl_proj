def test_health_is_public(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_version_has_commit(client):
    body = client.get("/version").json()
    assert body["version"] and body["commit"]


def test_root_redirects_to_docs(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/docs"


def test_missing_or_wrong_key_is_401(client):
    assert client.get("/me").status_code == 401
    assert client.get("/me", headers={"X-API-Key": "nope"}).status_code == 401


def test_me(client, key):
    assert client.get("/me", headers=key).json()["name"] == "test"
