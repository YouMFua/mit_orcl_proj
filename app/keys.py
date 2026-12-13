"""Command line key management: python -m app.keys create <name>"""
import sys

from app import auth, db

if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "create":
        sys.exit("usage: python -m app.keys create <name>")
    db.init()
    print(auth.create_key(sys.argv[2]))
