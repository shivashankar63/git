"""Repository: locates .minigit, wires the pieces together, and offers the low-level
snapshot / working-tree helpers the operations are built on."""

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .errors import (DirtyWorkingTreeError, InvalidRefError, MiniGitError,
                     NotARepositoryError, ObjectNotFoundError, PathError,
                     RepositoryExistsError)
from .index import Index
from .objects.base import EXEC_MODE, FILE_MODE, Entry
from .objects.blob import read_blob
from .objects.commit import Commit
from .objects.store import ObjectStore
from .objects.tree import flatten_tree
from .refs import Refs
from .utils.atomic_write import atomic_write, cleanup_tmp
from .utils.hashing import is_valid_object_id
from .utils.paths import GITDIR_NAME, normalize_repo_path, path_matches

FORMAT_VERSION = 1
_HEX_RE = re.compile(r"[0-9a-f]{4,64}")


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class MergeState:
    head: str | None = None  # commit being merged in
    message: str | None = None
    conflicts: list[dict] = field(default_factory=list)  # [{"path":..., "kind":...}]

    @property
    def active(self) -> bool:
        return self.head is not None


class Repository:
    def __init__(self, root):
        self.root = Path(root)
        self.gitdir = self.root / GITDIR_NAME
        self.objects_dir = self.gitdir / "objects"
        self.tmp_dir = self.gitdir / "tmp"
        self.index_path = self.gitdir / "index.json"
        self.store = ObjectStore(self.objects_dir, self.tmp_dir)
        self.refs = Refs(self.gitdir, self.tmp_dir)

    # -- creation / discovery -------------------------------------------
    @classmethod
    def init(cls, path) -> "Repository":
        root = Path(os.path.abspath(str(path)))
        repo = cls(root)
        if repo.gitdir.exists():
            raise RepositoryExistsError(f"a MiniGit repository already exists in {root}")
        for sub in ("objects", "refs/heads", "refs/tags", "logs", "tmp"):
            (repo.gitdir / sub).mkdir(parents=True, exist_ok=True)
        repo.refs.set_head_branch("main")  # 'main' is unborn until the first commit
        config = {"format_version": FORMAT_VERSION, "hash": "sha256", "author": "Developer"}
        atomic_write(repo.gitdir / "config.json",
                     (json.dumps(config, indent=2) + "\n").encode("utf-8"), tmp_dir=repo.tmp_dir)
        Index(repo.index_path, repo.tmp_dir).save()
        return repo

    @classmethod
    def find(cls, start=None) -> "Repository":
        current = Path(os.path.abspath(str(start) if start else os.getcwd()))
        for directory in [current, *current.parents]:
            if (directory / GITDIR_NAME).is_dir():
                repo = cls(directory)
                repo._startup()
                return repo
        raise NotARepositoryError("not a MiniGit repository (or any parent directory); run 'minigit init'")

    def _startup(self) -> None:
        self.config()  # validates format
        cleanup_tmp(self.tmp_dir)

    # -- config ---------------------------------------------------------
    def config(self) -> dict:
        try:
            data = json.loads((self.gitdir / "config.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise NotARepositoryError("repository config is missing or corrupt")
        if data.get("format_version") != FORMAT_VERSION:
            raise NotARepositoryError(f"unsupported repository format: {data.get('format_version')!r}")
        return data

    def author(self) -> str:
        return os.environ.get("MINIGIT_AUTHOR") or str(self.config().get("author") or "Developer")

    # -- index ----------------------------------------------------------
    def load_index(self) -> Index:
        return Index.load(self.index_path, self.tmp_dir)

    # -- commits --------------------------------------------------------
    def read_commit(self, commit_id: str) -> Commit:
        kind, data = self.store.read_object(commit_id)
        if kind != "commit":
            raise MiniGitError(f"object {commit_id} is a {kind}, not a commit")
        return Commit.parse(data)

    def snapshot_of(self, commit_id: str) -> dict[str, Entry]:
        return flatten_tree(self.store, self.read_commit(commit_id).tree)

    def head_snapshot(self) -> dict[str, Entry]:
        head = self.refs.head_commit()
        return {} if head is None else self.snapshot_of(head)

    def resolve_commit(self, spec: str) -> str:
        """Resolve HEAD, a branch, a tag, a full commit ID or a unique ID prefix."""
        if spec == "HEAD":
            head = self.refs.head_commit()
            if head is None:
                raise MiniGitError("HEAD does not point to a commit yet (no commits)")
            return head
        for lookup in (self.refs.branch_commit, self.refs.tag_commit):
            try:
                found = lookup(spec)
            except InvalidRefError:
                found = None
            if found:
                self.read_commit(found)
                return found
        if _HEX_RE.fullmatch(spec):
            if is_valid_object_id(spec):
                self.read_commit(spec)  # raises clearly if missing/not a commit
                return spec
            matches = []
            sub = self.objects_dir / spec[:2]
            if sub.is_dir():
                for item in sorted(sub.iterdir()):
                    if item.name.startswith(spec[2:]):
                        oid = spec[:2] + item.name
                        try:
                            kind, _ = self.store.read_object(oid)
                        except MiniGitError:
                            continue
                        if kind == "commit":
                            matches.append(oid)
            if len(matches) == 1:
                return matches[0]
            if len(matches) > 1:
                raise MiniGitError(f"ambiguous commit ID prefix '{spec}'")
        raise ObjectNotFoundError(f"unknown commit, branch or tag: '{spec}'")

    # -- merge state ----------------------------------------------------
    def merge_state(self) -> MergeState:
        head_file = self.gitdir / "MERGE_HEAD"
        if not head_file.is_file():
            return MergeState()
        head = head_file.read_text(encoding="utf-8").strip()
        if not is_valid_object_id(head):
            raise MiniGitError("MERGE_HEAD is corrupt; run 'minigit merge --abort'")
        msg_file, conflict_file = self.gitdir / "MERGE_MSG", self.gitdir / "MERGE_CONFLICTS"
        message = msg_file.read_text(encoding="utf-8") if msg_file.is_file() else None
        conflicts = []
        if conflict_file.is_file():
            try:
                conflicts = json.loads(conflict_file.read_text(encoding="utf-8"))
            except ValueError:
                raise MiniGitError("MERGE_CONFLICTS is corrupt; run 'minigit merge --abort'")
        return MergeState(head, message, conflicts)

    def write_merge_state(self, state: MergeState) -> None:
        # MERGE_HEAD is written last: its presence marks a merge in progress.
        atomic_write(self.gitdir / "MERGE_MSG", (state.message or "").encode("utf-8"), tmp_dir=self.tmp_dir)
        self.write_conflicts(state.conflicts)
        atomic_write(self.gitdir / "MERGE_HEAD", (state.head + "\n").encode("ascii"), tmp_dir=self.tmp_dir)

    def write_conflicts(self, conflicts: list[dict]) -> None:
        atomic_write(self.gitdir / "MERGE_CONFLICTS",
                     json.dumps(conflicts, indent=2).encode("utf-8"), tmp_dir=self.tmp_dir)

    def clear_merge_state(self) -> None:
        for name in ("MERGE_HEAD", "MERGE_MSG", "MERGE_CONFLICTS"):
            try:
                (self.gitdir / name).unlink()
            except FileNotFoundError:
                pass

    # -- reflog ---------------------------------------------------------
    def append_log(self, old: str | None, new: str | None, message: str) -> None:
        line = f"{old or '0' * 64} {new or '0' * 64} {self.author()} {now_iso()}\t{message}\n"
        log = self.gitdir / "logs" / "HEAD"
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError:
            pass  # the log is optional; never fail a command because of it

    # -- working tree ---------------------------------------------------
    def _mode_hint(self) -> dict[str, Entry]:
        hint = {}
        try:
            hint.update(self.head_snapshot())
        except MiniGitError:
            pass
        try:
            hint.update(self.load_index().snapshot())
        except MiniGitError:
            pass
        return hint

    def _file_mode(self, abs_path: str, rel: str, hint: dict[str, Entry]) -> str:
        if os.name == "nt":  # no exec bit on Windows: keep whatever is recorded
            return hint[rel].mode if rel in hint else FILE_MODE
        return EXEC_MODE if os.stat(abs_path).st_mode & 0o111 else FILE_MODE

    def iter_working_paths(self, rel: str = ".") -> tuple[list[str], list[str]]:
        """List regular files below `rel` (a file or directory). Returns (paths, skipped).

        .minigit is ignored; symlinks are skipped (reported in `skipped`);
        empty directories are not tracked.
        """
        start = self.root if rel == "." else self.root / rel
        paths: list[str] = []
        skipped: list[str] = []

        def visit(abs_dir: str, rel_dir: str) -> None:
            try:
                entries = sorted(os.scandir(abs_dir), key=lambda e: e.name)
            except OSError:
                return
            for entry in entries:
                if entry.name == GITDIR_NAME:
                    continue
                rel_path = entry.name if rel_dir == "" else f"{rel_dir}/{entry.name}"
                if entry.is_symlink():
                    skipped.append(rel_path)
                elif entry.is_dir(follow_symlinks=False):
                    visit(entry.path, rel_path)
                elif entry.is_file(follow_symlinks=False):
                    try:
                        normalize_repo_path(rel_path)
                    except PathError:
                        skipped.append(rel_path)
                    else:
                        paths.append(rel_path)

        if start.is_symlink():
            return [], [rel]
        if start.is_dir():
            visit(str(start), "" if rel == "." else rel)
        elif start.is_file():
            paths.append(rel)
        return paths, skipped

    def read_working_bytes(self, path: str) -> bytes:
        return (self.root / path).read_bytes()

    def working_entry(self, path: str, hint: dict[str, Entry] | None = None) -> Entry | None:
        """Entry for a working file, None if absent. A directory at `path` is reported
        as Entry('<directory>', '040000') so it never matches a real entry."""
        abs_path = self.root / path
        if abs_path.is_symlink():
            return Entry("<symlink>", "120000")
        if abs_path.is_dir():
            return Entry("<directory>", "040000")
        if not abs_path.is_file():
            return None
        hint = self._mode_hint() if hint is None else hint
        data = abs_path.read_bytes()
        return Entry(self.store.hash_object("blob", data), self._file_mode(str(abs_path), path, hint))

    def scan_working_tree(self, rel: str = ".") -> tuple[dict[str, Entry], list[str]]:
        hint = self._mode_hint()
        paths, skipped = self.iter_working_paths(rel)
        snapshot = {}
        for p in paths:
            abs_path = str(self.root / p)
            data = self.read_bytes_checked(abs_path)
            snapshot[p] = Entry(self.store.hash_object("blob", data), self._file_mode(abs_path, p, hint))
        return snapshot, skipped

    @staticmethod
    def read_bytes_checked(abs_path: str) -> bytes:
        try:
            with open(abs_path, "rb") as handle:
                return handle.read()
        except OSError as exc:
            raise MiniGitError(f"cannot read {abs_path}: {exc.strerror or exc}")

    # -- safety ---------------------------------------------------------
    def assert_no_staged_changes(self) -> None:
        if self.load_index().snapshot() != self.head_snapshot():
            raise DirtyWorkingTreeError(
                "you have staged changes; commit them or run 'minigit unstage .' first")

    def assert_safe_to_overwrite(self, old: dict[str, Entry], new: dict[str, Entry],
                                 overrides: dict[str, bytes] | None = None) -> list[str]:
        """Refuse to proceed if applying old -> new would destroy uncommitted work.
        Returns the list of changed paths."""
        overrides = overrides or {}
        changed = sorted(p for p in set(old) | set(new) if old.get(p) != new.get(p) or p in overrides)
        hint = {**old, **new}
        unsafe = []
        for p in changed:
            current = self.working_entry(p, hint)
            if current is None:
                continue  # nothing on disk to lose
            if p not in old:
                if current != new.get(p):
                    unsafe.append(f"{p} (untracked file would be overwritten)")
            elif current != old[p]:
                unsafe.append(f"{p} (has local changes)")
        deleted = {p for p in changed if p not in new}
        for p in changed:
            if p in new:
                parts = p.split("/")
                for i in range(1, len(parts)):
                    parent = "/".join(parts[:i])
                    if (self.root / parent).is_file() and parent not in deleted:
                        unsafe.append(f"{p} (blocked by existing file '{parent}')")
                        break
        if unsafe:
            raise DirtyWorkingTreeError(
                "this would overwrite uncommitted work; commit, restore or move these first:\n  "
                + "\n  ".join(unsafe))
        return changed

    # -- applying snapshots ---------------------------------------------
    def write_working_file(self, path: str, entry: Entry, data: bytes | None = None) -> None:
        if data is None:
            data = read_blob(self.store, entry.object_id)
        atomic_write(self.root / path, data, tmp_dir=self.tmp_dir, executable=entry.mode == EXEC_MODE)

    def remove_working_file(self, path: str) -> None:
        target = self.root / path
        try:
            target.unlink()
        except FileNotFoundError:
            return
        parent = target.parent
        while parent != self.root:
            try:
                parent.rmdir()  # only succeeds when empty
            except OSError:
                break
            parent = parent.parent

    def apply_snapshot(self, old: dict[str, Entry], new: dict[str, Entry],
                       overrides: dict[str, bytes] | None = None, check: bool = True) -> list[str]:
        """Make the working tree go from `old` to `new` (deleting before writing).
        `overrides` supplies literal file contents for some paths (e.g. conflict markers)."""
        overrides = overrides or {}
        changed = (self.assert_safe_to_overwrite(old, new, overrides) if check else
                   sorted(p for p in set(old) | set(new) if old.get(p) != new.get(p) or p in overrides))
        for p in changed:
            if p not in new:
                self.remove_working_file(p)
        for p in changed:
            if p in new:
                self.write_working_file(p, new[p], overrides.get(p))
        return changed

    def matching(self, paths, rel: str) -> list[str]:
        return [p for p in paths if path_matches(p, rel)]
