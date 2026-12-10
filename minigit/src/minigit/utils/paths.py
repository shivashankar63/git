"""Path helpers. Repository paths are always relative, '/'-separated strings."""

import os

from ..errors import PathError

GITDIR_NAME = ".minigit"


def normalize_repo_path(path: str) -> str:
    """Validate a stored (repo-relative) path and return it unchanged."""
    if not isinstance(path, str) or not path:
        raise PathError("empty path")
    if "\0" in path or (os.sep == "\\" and "\\" in path):
        raise PathError(f"invalid path: {path!r}")
    if path.startswith("/") or (len(path) > 1 and path[1] == ":"):
        raise PathError(f"path must be relative: {path!r}")
    for part in path.split("/"):
        if part in ("", ".", "..") or part == GITDIR_NAME:
            raise PathError(f"invalid path: {path!r}")
    return path


def to_repo_relative(root, cwd, user_path: str) -> str:
    """Turn a path typed by the user (relative to cwd) into a repo-relative path.

    Returns '.' for the repository root. Rejects paths outside the repository
    and paths inside .minigit.
    """
    absolute = os.path.abspath(os.path.join(str(cwd), user_path))
    try:
        rel = os.path.relpath(absolute, os.path.abspath(str(root)))
    except ValueError:
        raise PathError(f"path is outside the repository: {user_path}")
    if rel == ".." or rel.startswith(".." + os.sep):
        raise PathError(f"path is outside the repository: {user_path}")
    rel = rel.replace(os.sep, "/")
    if rel == ".":
        return "."
    if GITDIR_NAME in rel.split("/"):
        raise PathError(f"cannot use paths inside {GITDIR_NAME}: {user_path}")
    return rel


def path_matches(path: str, rel: str) -> bool:
    """True if repo path `path` is `rel` itself or lies below directory `rel`."""
    return rel == "." or path == rel or path.startswith(rel + "/")


def find_file_dir_conflicts(paths) -> list[str]:
    """Return paths that are used both as a file and as a directory."""
    pathset = set(paths)
    bad = set()
    for p in pathset:
        parts = p.split("/")
        for i in range(1, len(parts)):
            prefix = "/".join(parts[:i])
            if prefix in pathset:
                bad.add(prefix)
    return sorted(bad)
