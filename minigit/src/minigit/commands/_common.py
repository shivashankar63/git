from pathlib import Path

from ..repository import Repository
from ..utils.paths import to_repo_relative


def short(oid: str) -> str:
    return oid[:10]


def open_repo_with_paths(user_paths):
    """Find the repository and convert user paths (relative to cwd) to repo-relative ones."""
    repo = Repository.find()
    cwd = Path.cwd()
    return repo, [to_repo_relative(repo.root, cwd, p) for p in user_paths]
