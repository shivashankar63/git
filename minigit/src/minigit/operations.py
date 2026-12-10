"""Version-control operations: the logic behind the commands (no printing here)."""

import heapq
import itertools
from dataclasses import dataclass, field
from datetime import datetime

from .diff_engine import Change, diff_snapshots
from .errors import (DirtyWorkingTreeError, InvalidRefError, MergeError, MiniGitError,
                     PathError)
from .merge_engine import has_conflict_markers
from .objects.base import Entry
from .objects.commit import Commit
from .objects.tree import build_tree
from .repository import Repository, now_iso
from .refs import validate_ref_name
from .utils.paths import path_matches


# -- staging --------------------------------------------------------------------
def stage_paths(repo: Repository, rels: list[str]) -> list[tuple[str, str]]:
    """Stage files/directories. Returns [(action, path)] for entries that changed."""
    index = repo.load_index()
    merge = repo.merge_state()
    unresolved = {c["path"] for c in merge.conflicts}
    actions: list[tuple[str, str]] = []
    touched: set[str] = set()
    for rel in rels:
        found, _ = repo.iter_working_paths(rel)
        tracked = [p for p in index.paths() if path_matches(p, rel)]
        if not found and not tracked and rel != ".":
            raise PathError(f"pathspec '{rel}' did not match any files")
        hint = {**repo.head_snapshot(), **index.snapshot()}
        for path in found:
            data = repo.read_working_bytes(path)
            if path in unresolved and has_conflict_markers(data):
                raise MergeError(f"'{path}' still contains conflict markers; resolve them first")
            entry = repo.working_entry(path, hint)
            entry = Entry(repo.store.write_object("blob", data), entry.mode)
            touched.add(path)
            if index.get(path) != entry:
                actions.append(("update" if path in index else "add", path))
                index.set(path, entry)
        for path in tracked:
            if path not in found:
                touched.add(path)
                index.remove(path)
                actions.append(("delete", path))
    index.save()
    if unresolved & touched:
        remaining = [c for c in merge.conflicts if c["path"] not in touched]
        repo.write_conflicts(remaining)
    return actions


def unstage_paths(repo: Repository, rels: list[str]) -> list[str]:
    index = repo.load_index()
    head = repo.head_snapshot()
    done = []
    for rel in rels:
        paths = [p for p in set(index.paths()) | set(head) if path_matches(p, rel)]
        if not paths:
            raise PathError(f"pathspec '{rel}' did not match any tracked files")
        for p in sorted(paths):
            if index.get(p) == head.get(p):
                continue
            if p in head:
                index.set(p, head[p])
            else:
                index.remove(p)
            done.append(p)
    index.save()
    return done


# -- status ---------------------------------------------------------------------
@dataclass
class StatusReport:
    branch: str | None
    unborn: bool
    staged: list[Change] = field(default_factory=list)
    unstaged: list[Change] = field(default_factory=list)
    untracked: list[str] = field(default_factory=list)
    conflicts: list[dict] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    merging: bool = False

    @property
    def clean(self) -> bool:
        return not (self.staged or self.unstaged or self.untracked or self.conflicts)


def compute_status(repo: Repository) -> StatusReport:
    head_commit = repo.refs.head_commit()
    head = {} if head_commit is None else repo.snapshot_of(head_commit)
    index = repo.load_index().snapshot()
    work, skipped = repo.scan_working_tree()
    merge = repo.merge_state()
    unstaged = []
    for path, entry in sorted(index.items()):
        current = work.get(path)
        if current is None:
            unstaged.append(Change(path, "deleted", entry, None))
        elif current != entry:
            unstaged.append(Change(path, "modified", entry, current))
    return StatusReport(
        branch=repo.refs.current_branch(), unborn=head_commit is None,
        staged=diff_snapshots(head, index), unstaged=unstaged,
        untracked=sorted(set(work) - set(index)), conflicts=merge.conflicts,
        skipped=skipped, merging=merge.active)


# -- commit ---------------------------------------------------------------------
def create_commit(repo: Repository, message: str | None, allow_empty: bool = False) -> str:
    merge = repo.merge_state()
    branch = repo.refs.current_branch()
    if branch is None:
        raise MiniGitError("detached HEAD is not supported; switch to a branch first")
    if merge.conflicts:
        raise MergeError("unresolved conflicts remain: " + ", ".join(c["path"] for c in merge.conflicts)
                         + "\nresolve them and run 'minigit add <file>'")
    message = (message if message is not None else (merge.message or "")).strip()
    if not message:
        raise MiniGitError("commit message must not be empty (use -m \"message\")")
    index = repo.load_index().snapshot()
    parent = repo.refs.head_commit()
    head = {} if parent is None else repo.snapshot_of(parent)
    if index == head and not allow_empty and not merge.active:
        raise MiniGitError("nothing to commit (no staged changes)")
    for path, entry in index.items():  # every blob must exist before we reference it
        if not repo.store.object_exists(entry.object_id):
            raise MiniGitError(f"index refers to a missing object for '{path}'")
    tree_id = build_tree(repo.store, index)
    parents = ([parent] if parent else []) + ([merge.head] if merge.active else [])
    commit = Commit(tree_id, parents, repo.author(), now_iso(), message)
    commit_id = repo.store.write_object("commit", commit.serialize())
    repo.refs.set_branch(branch, commit_id)  # last: all objects are already safely on disk
    repo.clear_merge_state()
    repo.append_log(parent, commit_id, f"commit: {message.splitlines()[0]}")
    return commit_id


# -- history --------------------------------------------------------------------
def _timestamp(commit: Commit) -> float:
    try:
        return datetime.fromisoformat(commit.timestamp).timestamp()
    except ValueError:
        return 0.0


def iter_history(repo: Repository, start: str):
    """Yield (id, Commit) newest first across all parents. Raises MiniGitError on a
    missing or malformed parent, after yielding everything before it."""
    counter = itertools.count()
    heap: list = []
    seen: set[str] = set()

    def push(cid: str) -> None:
        if cid in seen:
            return
        seen.add(cid)
        commit = repo.read_commit(cid)
        heapq.heappush(heap, (-_timestamp(commit), next(counter), cid, commit))

    push(start)
    while heap:
        _, _, cid, commit = heapq.heappop(heap)
        yield cid, commit
        for parent in commit.parents:
            push(parent)


# -- branches / checkout ---------------------------------------------------------
def create_branch(repo: Repository, name: str, start: str | None = None) -> str:
    validate_ref_name(name)
    if repo.refs.branch_exists(name):
        raise InvalidRefError(f"branch '{name}' already exists")
    commit_id = repo.resolve_commit(start) if start else repo.refs.head_commit()
    if commit_id is None:
        raise MiniGitError("cannot create a branch before the first commit")
    repo.refs.set_branch(name, commit_id)  # just a pointer; no objects are copied
    return commit_id


def delete_branch(repo: Repository, name: str) -> None:
    if repo.refs.current_branch() == name:
        raise MiniGitError(f"cannot delete the branch you are on ('{name}')")
    if not repo.refs.branch_exists(name):
        raise InvalidRefError(f"branch '{name}' does not exist")
    repo.refs.delete_branch(name)


def checkout_branch(repo: Repository, name: str, create: bool = False) -> str:
    if repo.merge_state().active:
        raise MergeError("a merge is in progress: finish it or run 'minigit merge --abort'")
    validate_ref_name(name)
    current = repo.refs.current_branch()
    if create:
        if repo.refs.branch_exists(name):
            raise InvalidRefError(f"branch '{name}' already exists")
        head = repo.refs.head_commit()
        if head is not None:
            repo.refs.set_branch(name, head)
        repo.refs.set_head_branch(name)  # on an unborn branch this just renames the unborn branch
        return f"Switched to a new branch '{name}'"
    target = repo.refs.branch_commit(name)
    if target is None:
        raise InvalidRefError(f"branch '{name}' does not exist (detached HEAD is not supported)")
    if name == current:
        return f"Already on '{name}'"
    repo.assert_no_staged_changes()
    old, new = repo.head_snapshot(), repo.snapshot_of(target)
    repo.apply_snapshot(old, new)  # safety check happens before any file is touched
    index = repo.load_index()
    index.replace(new)
    index.save()
    previous = repo.refs.head_commit()
    repo.refs.set_head_branch(name)
    repo.append_log(previous, target, f"checkout: moving to {name}")
    return f"Switched to branch '{name}'"


# -- reset / tag -------------------------------------------------------------------
def reset(repo: Repository, spec: str, mode: str) -> str:
    branch = repo.refs.current_branch()
    if branch is None:
        raise MiniGitError("detached HEAD is not supported")
    target = repo.resolve_commit(spec)
    previous = repo.refs.head_commit()
    if mode == "mixed":
        index = repo.load_index()
        index.replace(repo.snapshot_of(target))
        index.save()
    repo.refs.set_branch(branch, target)
    repo.clear_merge_state()
    repo.append_log(previous, target, f"reset --{mode}: {spec}")
    return target


def create_tag(repo: Repository, name: str, spec: str | None = None) -> str:
    validate_ref_name(name, "tag")
    if repo.refs.tag_commit(name):
        raise InvalidRefError(f"tag '{name}' already exists")
    commit_id = repo.resolve_commit(spec or "HEAD")
    repo.refs.set_tag(name, commit_id)
    return commit_id


# -- restore -------------------------------------------------------------------------
def restore_paths(repo: Repository, rels: list[str], source: str | None = None,
                  force: bool = False, stage: bool = False) -> list[str]:
    """Restore files into the working tree from the index (default) or a commit.

    A file whose working copy differs from the index is "locally modified" and is only
    overwritten with force=True. A missing working file can always be restored.
    """
    index = repo.load_index()
    snapshot = repo.snapshot_of(repo.resolve_commit(source)) if source else index.snapshot()
    targets: list[str] = []
    for rel in rels:
        matched = [p for p in snapshot if path_matches(p, rel)]
        if not matched:
            where = f"commit {source}" if source else "the index"
            raise PathError(f"pathspec '{rel}' did not match any file in {where}")
        targets += matched
    hint = {**repo.head_snapshot(), **index.snapshot(), **snapshot}
    protected = []
    todo = []
    for path in sorted(set(targets)):
        current = repo.working_entry(path, hint)
        if current == snapshot[path] and (not stage or index.get(path) == snapshot[path]):
            continue
        if current is not None and current != index.get(path) and current != snapshot[path] and not force:
            protected.append(path)
        todo.append(path)
    if protected:
        raise DirtyWorkingTreeError(
            "refusing to overwrite local modifications (use --force to discard them):\n  "
            + "\n  ".join(protected))
    for path in todo:
        repo.write_working_file(path, snapshot[path])
        if stage:
            index.set(path, snapshot[path])
    if stage and todo:
        index.save()
    return todo
