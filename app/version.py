"""Works out which git commit the running code came from."""
import os
import subprocess
from functools import lru_cache
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent


def _from_git_files(git_dir: Path) -> str | None:
    """Read the commit without the git program: .git/HEAD names a branch, the branch file has the hash.

    Needed on the server, where the service runs as its own user and git
    refuses to work in a repo owned by someone else ("dubious ownership").
    """
    try:
        head = (git_dir / "HEAD").read_text().strip()
        if not head.startswith("ref: "):
            return head[:7]  # detached HEAD: the file holds the hash itself
        ref = head[5:]
        ref_file = git_dir / ref
        if ref_file.exists():
            return ref_file.read_text().strip()[:7]
        # after "git gc" branch hashes move into packed-refs: "<hash> <ref>" per line
        for line in (git_dir / "packed-refs").read_text().splitlines():
            if line.endswith(" " + ref):
                return line.split()[0][:7]
    except OSError:
        pass
    return None


@lru_cache
def git_commit() -> str:
    """Commit hash, looked up once at first call.

    1. GIT_COMMIT env var, if the deploy script set it;
    2. otherwise ask git in the repo folder;
    3. otherwise read .git/HEAD and the branch file directly;
    4. "unknown" if nothing works (e.g. code copied without .git).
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
        pass
    return _from_git_files(REPO_DIR / ".git") or "unknown"
