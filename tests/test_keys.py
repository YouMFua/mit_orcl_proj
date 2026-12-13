from app import auth, keys


def test_revoked_key_gets_403_and_restore_works(client, key, capsys):
    assert client.get("/me", headers=key).status_code == 200
    keys.main(["revoke", "test"])
    r = client.get("/me", headers=key)
    assert r.status_code == 403 and "revoked" in r.json()["detail"]
    keys.main(["restore", "1"])
    assert client.get("/me", headers=key).status_code == 200


def test_revoke_keeps_data(client, key):
    client.post("/follows", headers=key, json={"topic": "ai"})
    keys.main(["revoke", "test"])
    keys.main(["restore", "test"])
    assert [f["topic"] for f in client.get("/follows", headers=key).json()] == ["ai"]


def test_list_never_prints_keys(client, key, capsys):
    keys.main(["revoke", "test"])
    keys.main(["list"])
    out = capsys.readouterr().out
    assert "test" in out and "REVOKED" in out and key["X-API-Key"] not in out


def test_ambiguous_name_needs_id(client, key):
    auth.create_key("test")  # a second key with the same name
    try:
        keys.main(["revoke", "test"])
    except SystemExit as e:
        assert "use the id" in str(e)
    else:
        raise AssertionError("expected an error")


def test_migration_adds_column_to_old_table(tmp_path, monkeypatch):
    import sqlite3
    from app import db
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:  # api_keys as it was before revoked_at existed
        conn.execute("CREATE TABLE api_keys (id INTEGER PRIMARY KEY, name TEXT NOT NULL,"
                     " key_hash TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL DEFAULT (datetime('now')))")
    monkeypatch.setattr(db, "DB_PATH", path)
    db.init()
    with sqlite3.connect(path) as conn:
        assert "revoked_at" in [r[1] for r in conn.execute("PRAGMA table_info(api_keys)")]
