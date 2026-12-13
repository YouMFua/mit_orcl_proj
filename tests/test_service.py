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


def test_commit_from_git_files(tmp_path):
    from app.version import _from_git_files
    git = tmp_path / ".git"
    (git / "refs/heads").mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n")
    (git / "refs/heads/main").write_text("abcdef1234567890\n")
    assert _from_git_files(git) == "abcdef1"
    (git / "refs/heads/main").unlink()
    (git / "packed-refs").write_text("# pack-refs\n1234567aaaa refs/heads/main\n")
    assert _from_git_files(git) == "1234567"
    assert _from_git_files(tmp_path / "missing") is None
