"""Fast git repository detection and cached porcelain status queries.

``find_repo_root`` walks parent directories looking for ``.git`` (directory or
worktree file) — no subprocess needed. ``get_git_status`` runs
``git status --porcelain=v1 -b -z`` with a short timeout and caches the result
per repository root for a couple of seconds, so rapid UI refreshes stay cheap.
"""

from __future__ import annotations

import os
import subprocess
import threading
import time

#: Hard cap for the git subprocess, so a stuck repo never hangs the UI.
GIT_TIMEOUT_S = 2.0
#: How long a cached status stays fresh.
CACHE_TTL_S = 2.0

_cache: dict[str, tuple[float, dict]] = {}


def find_repo_root(directory: str) -> str | None:
    """Nearest enclosing git repository root, or None when outside a repo."""
    current = os.path.abspath(directory)
    if os.path.isfile(current):  # allow passing a file path
        current = os.path.dirname(current)
    while True:
        dot_git = os.path.join(current, ".git")
        if os.path.isdir(dot_git) or os.path.isfile(dot_git):  # worktrees/submodules use a file
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent


def is_git_repo(directory: str) -> bool:
    """True when *directory* sits inside a git working tree."""
    return find_repo_root(directory) is not None


def clear_cache():
    """Drop all cached status results (e.g. after external git activity)."""
    _cache.clear()


def get_git_status_async(directory: str, on_ready) -> None:
    """Fetch status off the caller's thread; deliver via ``on_ready(info)``.

    Cache hit (fresh within CACHE_TTL_S) → ``on_ready`` runs synchronously.
    Miss → a daemon thread runs the same capped subprocess and calls
    ``on_ready`` with the fresh result when it lands, so a slow or wedged
    repo can never block the GUI thread. ``on_ready(None)`` outside a repo.
    The callback runs on the worker thread on a miss — Qt callers should
    marshal it (e.g. emit a signal) before touching widgets.
    """
    root = find_repo_root(directory)
    if root is None:
        on_ready(None)
        return
    now = time.monotonic()
    cached = _cache.get(root)
    if cached is not None and (now - cached[0]) < CACHE_TTL_S:
        on_ready(_copy_status(cached[1]))
        return

    def work():
        status = _query_git(root)
        _cache[root] = (time.monotonic(), status)
        on_ready(_copy_status(status))

    threading.Thread(target=work, daemon=True, name="ultrafinder-git-status").start()


def get_git_status(directory: str, *, force_refresh: bool = False) -> dict:
    """Branch name and per-file status for the repo containing *directory*.

    Returns {"branch": str | None, "root": str | None, "files": {path: status}}
    where status letters include M (modified), A (added), D (deleted),
    R (renamed) and ? (untracked); paths are relative to the repo root with
    forward slashes. ``branch`` is None outside a repo or on a detached HEAD.
    Results are cached per repo root for CACHE_TTL_S seconds.
    """
    root = find_repo_root(directory)
    if root is None:
        return {"branch": None, "root": None, "files": {}}
    now = time.monotonic()
    cached = _cache.get(root)
    if cached is not None and not force_refresh and (now - cached[0]) < CACHE_TTL_S:
        return _copy_status(cached[1])
    status = _query_git(root)
    _cache[root] = (now, status)
    return _copy_status(status)


# ------------------------------------------------------------------ internals


def _copy_status(status: dict) -> dict:
    return {"branch": status["branch"], "root": status["root"], "files": dict(status["files"])}


def _query_git(root: str) -> dict:
    try:
        proc = subprocess.run(
            ["git", "-C", root, "status", "--porcelain=v1", "-b", "-z", "--untracked-files=normal"],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_S,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {"branch": None, "root": root, "files": {}}
    if proc.returncode != 0:
        return {"branch": None, "root": root, "files": {}}
    return _parse_porcelain_z(proc.stdout, root)


def _parse_porcelain_z(out: str, root: str) -> dict:
    branch = None
    files: dict[str, str] = {}
    tokens = out.split("\0")
    if tokens and tokens[-1] == "":
        tokens.pop()
    index = 0
    while index < len(tokens):
        token = tokens[index]
        index += 1
        if not token:
            continue
        if token.startswith("## "):
            branch = _parse_branch(token[3:])
            continue
        if len(token) < 4:  # XY + space + at least one path character
            continue
        xy = token[:2]
        path = token[3:]
        if xy == "??":
            files[path] = "?"
            continue
        x, y = xy
        if x in ("R", "C") and index < len(tokens):
            index += 1  # -z mode: the rename source follows as its own token
            files[path] = "R"
            continue
        status = x if x not in (" ", "?") else y
        if status in (" ", "?"):
            status = "?"
        files[path] = status
    return {"branch": branch, "root": root, "files": files}


def _parse_branch(rest: str) -> str | None:
    rest = rest.strip()
    if not rest or rest.startswith("HEAD"):
        return None  # detached HEAD
    if rest.startswith("No commits yet on"):
        return rest.rsplit(" ", 1)[-1] or None
    return rest.split("...", 1)[0] or None
