"""Works out which git commit the running code came from."""
import os
import subprocess
from functools import lru_cache
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent


@lru_cache
def git_commit() -> str:
    """Commit hash, looked up once at first call.

    1. GIT_COMMIT env var, if the deploy script set it;
    2. otherwise ask git in the repo folder;
    3. "unknown" if neither works (e.g. code copied without .git).
    """
    env = os.environ.get("GIT_COMMIT")
    if env:
        return env
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_DIR, capture_output=True, text=True, timeout=5, check=True,
        )
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"
