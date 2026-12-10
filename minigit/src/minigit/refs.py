"""References: HEAD, branches and tags. Each is a tiny file holding a commit ID."""

import re
from dataclasses import dataclass
from pathlib import Path

from .errors import InvalidRefError
from .utils.atomic_write import atomic_write
from .utils.hashing import is_valid_object_id

_NAME_RE = re.compile(r"[A-Za-z0-9._\-/]+")
HEAD_PREFIX = "ref: refs/heads/"


def validate_ref_name(name: str, what: str = "branch") -> str:
    bad = (
        not name
        or not _NAME_RE.fullmatch(name)
        or name == "HEAD"
        or name.startswith(("-", "/"))
        or name.endswith(("/", "."))
        or ".." in name
        or "//" in name
        or any(part.startswith(".") or part.endswith(".lock") for part in name.split("/"))
    )
    if bad:
        raise InvalidRefError(f"invalid {what} name: {name!r}")
    return name


@dataclass(frozen=True)
class HeadState:
    branch: str | None  # branch name, or None when detached
    commit: str | None  # commit ID when detached


class Refs:
    def __init__(self, gitdir, tmp_dir):
        self.gitdir = Path(gitdir)
        self.tmp_dir = Path(tmp_dir)
        self.head_path = self.gitdir / "HEAD"
        self.heads_dir = self.gitdir / "refs" / "heads"
        self.tags_dir = self.gitdir / "refs" / "tags"

    # -- low level ------------------------------------------------------
    def _write(self, path: Path, text: str) -> None:
        atomic_write(path, text.encode("utf-8"), tmp_dir=self.tmp_dir)

    def _read_commit_file(self, path: Path, label: str) -> str | None:
        if not path.is_file():
            return None
        text = path.read_text(encoding="utf-8").strip()
        if not is_valid_object_id(text):
            raise InvalidRefError(f"{label} does not contain a valid commit ID")
        return text

    def _list(self, base: Path) -> list[str]:
        if not base.is_dir():
            return []
        return sorted(p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file())

    # -- HEAD -----------------------------------------------------------
    def read_head(self) -> HeadState:
        try:
            text = self.head_path.read_text(encoding="utf-8").strip()
        except OSError:
            raise InvalidRefError("HEAD is missing or unreadable")
        if text.startswith(HEAD_PREFIX):
            return HeadState(validate_ref_name(text[len(HEAD_PREFIX):]), None)
        if is_valid_object_id(text):
            return HeadState(None, text)
        raise InvalidRefError(f"HEAD is malformed: {text!r}")

    def set_head_branch(self, name: str) -> None:
        validate_ref_name(name)
        self._write(self.head_path, HEAD_PREFIX + name + "\n")

    def current_branch(self) -> str | None:
        return self.read_head().branch

    def head_commit(self) -> str | None:
        """Current commit ID, or None when the branch is unborn."""
        head = self.read_head()
        if head.branch is None:
            return head.commit
        return self.branch_commit(head.branch)

    # -- branches -------------------------------------------------------
    def branch_commit(self, name: str) -> str | None:
        validate_ref_name(name)
        return self._read_commit_file(self.heads_dir / name, f"branch '{name}'")

    def branch_exists(self, name: str) -> bool:
        return self.branch_commit(name) is not None

    def set_branch(self, name: str, commit_id: str) -> None:
        validate_ref_name(name)
        if not is_valid_object_id(commit_id):
            raise InvalidRefError("refusing to store an invalid commit ID")
        try:
            self._write(self.heads_dir / name, commit_id + "\n")
        except OSError as exc:
            raise InvalidRefError(f"cannot create branch '{name}': {exc}")

    def delete_branch(self, name: str) -> None:
        validate_ref_name(name)
        path = self.heads_dir / name
        if path.is_file():
            path.unlink()

    def list_branches(self) -> list[str]:
        return self._list(self.heads_dir)

    # -- tags -----------------------------------------------------------
    def tag_commit(self, name: str) -> str | None:
        validate_ref_name(name, "tag")
        return self._read_commit_file(self.tags_dir / name, f"tag '{name}'")

    def set_tag(self, name: str, commit_id: str) -> None:
        validate_ref_name(name, "tag")
        try:
            self._write(self.tags_dir / name, commit_id + "\n")
        except OSError as exc:
            raise InvalidRefError(f"cannot create tag '{name}': {exc}")

    def list_tags(self) -> list[str]:
        return self._list(self.tags_dir)
