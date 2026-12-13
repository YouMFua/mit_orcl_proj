"""Command line key management.

    python -m app.keys create <name>      new key, printed once
    python -m app.keys list               all keys (never the keys themselves)
    python -m app.keys revoke <id|name>   ban: the key gets 403, its library and follows are kept
    python -m app.keys restore <id|name>  undo a revoke
"""
import sys

from app import auth, db

USAGE = __doc__.split("\n\n", 1)[1]


def pick(which: str) -> dict:
    found = auth.find_keys(which)
    if not found:
        sys.exit(f"no key with id or name '{which}'")
    if len(found) > 1:
        ids = ", ".join(str(k["id"]) for k in found)
        sys.exit(f"several keys are called '{which}' (ids {ids}); use the id")
    return found[0]


def main(args: list[str]) -> None:
    db.init()
    if len(args) == 2 and args[0] == "create":
        print(auth.create_key(args[1]))
    elif args == ["list"]:
        with db.connect() as conn:
            rows = conn.execute("SELECT id, name, created_at, revoked_at FROM api_keys ORDER BY id").fetchall()
        print(f"{'id':>3}  {'name':<20} {'created (UTC)':<20} status")
        for r in rows:
            status = f"REVOKED {r['revoked_at']}" if r["revoked_at"] else "active"
            print(f"{r['id']:>3}  {r['name']:<20} {r['created_at']:<20} {status}")
    elif len(args) == 2 and args[0] in ("revoke", "restore"):
        key = pick(args[1])
        auth.set_revoked(key["id"], args[0] == "revoke")
        print(f"key {key['id']} ({key['name']}) {'revoked' if args[0] == 'revoke' else 'restored'}")
    else:
        sys.exit("usage:\n" + USAGE)


if __name__ == "__main__":
    main(sys.argv[1:])
