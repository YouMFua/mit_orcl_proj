import pytest

from app import auth, db, ratelimit


@pytest.fixture
def small_limit(monkeypatch):
    monkeypatch.setattr(ratelimit, "LIMIT", 3)
    monkeypatch.setattr(ratelimit, "WINDOW", 60)


def test_rate_limit_returns_429_with_retry_after(client, key, small_limit):
    codes = [client.get("/me", headers=key).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    r = client.get("/me", headers=key)
    assert int(r.headers["retry-after"]) > 0 and r.headers["x-ratelimit-remaining"] == "0"


def test_rate_limit_headers_count_down(client, key, small_limit):
    assert [client.get("/me", headers=key).headers["x-ratelimit-remaining"] for _ in range(3)] == ["2", "1", "0"]


def test_rate_limit_is_per_key(client, key, small_limit):
    for _ in range(3):
        client.get("/me", headers=key)
    other = {"X-API-Key": auth.create_key("other")}
    assert client.get("/me", headers=key).status_code == 429
    assert client.get("/me", headers=other).status_code == 200


def test_window_slides(client, key, small_limit, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: now[0])
    for _ in range(3):
        client.get("/me", headers=key)
    assert client.get("/me", headers=key).status_code == 429
    now[0] += 61  # the first three are now older than the window
    assert client.get("/me", headers=key).status_code == 200


def test_service_endpoints_are_not_limited(client, small_limit):
    assert all(client.get("/health").status_code == 200 for _ in range(10))


def test_every_request_is_logged(client, key):
    client.get("/health")
    client.get("/me", headers=key)
    client.get("/me", headers={"X-API-Key": "wrong"})
    client.get("/library/999", headers=key)
    with db.connect() as conn:
        rows = [dict(r) for r in conn.execute("SELECT key_id, method, path, status FROM request_log ORDER BY id")]
    assert rows == [
        {"key_id": None, "method": "GET", "path": "/health", "status": 200},
        {"key_id": 1, "method": "GET", "path": "/me", "status": 200},
        {"key_id": None, "method": "GET", "path": "/me", "status": 401},
        {"key_id": 1, "method": "GET", "path": "/library/999", "status": 404},
    ]


def test_log_never_contains_the_key(client, key):
    client.get("/me", headers=key)
    with db.connect() as conn:
        dump = str([tuple(r) for r in conn.execute("SELECT * FROM request_log")])
    assert key["X-API-Key"] not in dump


def test_usage(client, key):
    client.get("/topics", headers=key)
    client.get("/topics", headers=key)
    body = client.get("/me/usage?recent=5", headers=key).json()
    assert body["rate_limit"]["limit"] == ratelimit.LIMIT
    assert {"method": "GET", "path": "/topics", "count": 2} .items() <= body["last_24h"]["by_endpoint"][0].items()
    assert body["recent"][0]["path"] == "/topics"  # the /me/usage call itself is logged after it answers
