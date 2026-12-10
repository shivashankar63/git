"""Three-way merge.

Supported: text files with line-based changes; add/add, modify/modify and
delete/modify (reported as conflicts). NOT supported: renames (seen as a delete plus an
add), binary merges (always a conflict), directory/file clashes (merge is refused).
"""

import difflib
from collections import deque
from dataclasses import dataclass, field

from .diff_engine import is_binary, split_lines
from .errors import DirtyWorkingTreeError, MergeError
from .objects.base import Entry
from .objects.blob import read_blob
from .objects.commit import Commit
from .repository import MergeState, Repository, now_iso
from .objects.tree import build_tree
from .utils.paths import find_file_dir_conflicts


# -- history graph ------------------------------------------------------------
def ancestors(repo: Repository, commit_id: str) -> set[str]:
    """All commits reachable from commit_id, including itself."""
    seen = {commit_id}
    queue = deque([commit_id])
    while queue:
        for parent in repo.read_commit(queue.popleft()).parents:
            if parent not in seen:
                seen.add(parent)
                queue.append(parent)
    return seen


def merge_base(repo: Repository, a: str, b: str) -> str | None:
    """Best common ancestor: a common ancestor that is not an ancestor of another one."""
    common = ancestors(repo, a) & ancestors(repo, b)
    if not common:
        return None
    redundant = set()
    for c in common:
        redundant |= ancestors(repo, c) - {c}
    best = sorted(common - redundant)
    if len(best) > 1:  # criss-cross history: pick the most recent (documented simplification)
        best.sort(key=lambda c: repo.read_commit(c).timestamp, reverse=True)
    return best[0]


# -- line-level merge ----------------------------------------------------------
def _match_map(a: list[str], b: list[str]) -> dict[int, int]:
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    mapping = {}
    for block in matcher.get_matching_blocks():
        for k in range(block.size):
            mapping[block.a + k] = block.b + k
    return mapping


def _end_with_newline(lines: list[str]) -> list[str]:
    if lines and not lines[-1].endswith("\n"):
        return lines[:-1] + [lines[-1] + "\n"]
    return lines


def merge_lines(base: list[str], ours: list[str], theirs: list[str],
                ours_label: str, theirs_label: str) -> tuple[list[str], bool]:
    """diff3-style merge. Lines unchanged on both sides anchor the file; between anchors,
    a side that did not change takes the other side's version; two different changes in
    the same gap are a conflict."""
    mo, mt = _match_map(base, ours), _match_map(base, theirs)
    anchors = [(i, mo[i], mt[i]) for i in range(len(base)) if i in mo and i in mt]
    anchors.append((len(base), len(ours), len(theirs)))
    out: list[str] = []
    conflict = False
    pb = po = pt = 0
    for bi, oi, ti in anchors:
        base_c, ours_c, theirs_c = base[pb:bi], ours[po:oi], theirs[pt:ti]
        if ours_c == base_c:
            out += theirs_c
        elif theirs_c == base_c or ours_c == theirs_c:
            out += ours_c
        else:
            conflict = True
            out += [f"<<<<<<< {ours_label}\n"] + _end_with_newline(ours_c)
            out += ["=======\n"] + _end_with_newline(theirs_c) + [f">>>>>>> {theirs_label}\n"]
        if bi < len(base):
            out.append(base[bi])
        pb, po, pt = bi + 1, oi + 1, ti + 1
    return out, conflict


def has_conflict_markers(data: bytes) -> bool:
    lines = data.split(b"\n")
    starts = any(l.startswith(b"<<<<<<< ") or l.rstrip(b"\r") == b"<<<<<<<" for l in lines)
    ends = any(l.startswith(b">>>>>>> ") or l.rstrip(b"\r") == b">>>>>>>" for l in lines)
    return starts and ends


# -- snapshot-level merge ------------------------------------------------------
@dataclass
class MergeResult:
    entries: dict[str, Entry]                 # new index contents
    overrides: dict[str, bytes] = field(default_factory=dict)  # working files with markers
    conflicts: list[dict] = field(default_factory=list)


def merge_snapshots(repo: Repository, base: dict[str, Entry], ours: dict[str, Entry],
                    theirs: dict[str, Entry], ours_label: str, theirs_label: str) -> MergeResult:
    result = MergeResult(entries={})

    def conflict(path: str, kind: str, index_entry: Entry, content: bytes) -> None:
        result.entries[path] = index_entry
        result.overrides[path] = content
        result.conflicts.append({"path": path, "kind": kind})

    for path in sorted(set(base) | set(ours) | set(theirs)):
        b, o, t = base.get(path), ours.get(path), theirs.get(path)
        if o == t:
            chosen = o
        elif b == o:
            chosen = t
        elif b == t:
            chosen = o
        else:
            chosen = None
            if o is None or t is None:  # delete/modify
                survivor = t if o is None else o
                kind = "deleted by us, modified by them" if o is None else "modified by us, deleted by them"
                conflict(path, kind, survivor, read_blob(repo.store, survivor.object_id))
            else:
                base_data = read_blob(repo.store, b.object_id) if b else b""
                ours_data = read_blob(repo.store, o.object_id)
                theirs_data = read_blob(repo.store, t.object_id)
                kind = "both added" if b is None else "both modified"
                mode = o.mode if (b is None or o.mode != b.mode) else t.mode
                if is_binary(base_data) or is_binary(ours_data) or is_binary(theirs_data):
                    conflict(path, kind + " (binary file; cannot merge)", o, ours_data)
                else:
                    merged, bad = merge_lines(split_lines(base_data.decode("utf-8")),
                                              split_lines(ours_data.decode("utf-8")),
                                              split_lines(theirs_data.decode("utf-8")),
                                              ours_label, theirs_label)
                    data = "".join(merged).encode("utf-8")
                    if bad:
                        conflict(path, kind, o, data)
                    else:
                        result.entries[path] = Entry(repo.store.write_object("blob", data), mode)
            continue
        if chosen is not None:
            result.entries[path] = chosen

    clashes = find_file_dir_conflicts(result.entries)
    if clashes:
        raise MergeError(f"unsupported: '{clashes[0]}' is a file on one side and a directory on the other")
    return result


# -- the merge command's engine ------------------------------------------------
@dataclass
class MergeOutcome:
    kind: str  # "up-to-date" | "fast-forward" | "merged" | "conflict"
    commit_id: str | None = None
    conflicts: list[dict] = field(default_factory=list)


def perform_merge(repo: Repository, target_spec: str) -> MergeOutcome:
    if repo.merge_state().active:
        raise MergeError("a merge is already in progress: resolve and commit it, or run 'minigit merge --abort'")
    branch = repo.refs.current_branch()
    if branch is None:
        raise MergeError("detached HEAD is not supported")
    ours_id = repo.refs.head_commit()
    if ours_id is None:
        raise MergeError("cannot merge into a branch with no commits")
    theirs_id = repo.resolve_commit(target_spec)
    repo.assert_no_staged_changes()

    if theirs_id in ancestors(repo, ours_id):
        return MergeOutcome("up-to-date", ours_id)

    ours_snap, theirs_snap = repo.snapshot_of(ours_id), repo.snapshot_of(theirs_id)

    if ours_id in ancestors(repo, theirs_id):  # fast-forward: no divergent work on our side
        repo.apply_snapshot(ours_snap, theirs_snap)
        index = repo.load_index()
        index.replace(theirs_snap)
        index.save()
        repo.refs.set_branch(branch, theirs_id)
        repo.append_log(ours_id, theirs_id, f"merge {target_spec}: fast-forward")
        return MergeOutcome("fast-forward", theirs_id)

    base_id = merge_base(repo, ours_id, theirs_id)
    base_snap = repo.snapshot_of(base_id) if base_id else {}
    result = merge_snapshots(repo, base_snap, ours_snap, theirs_snap, branch, target_spec)
    message = (f"Merge branch '{target_spec}' into {branch}"
               if repo.refs.branch_exists(target_spec) else f"Merge '{target_spec}' into {branch}")

    # Safety check first, so a refusal leaves everything untouched.
    repo.assert_safe_to_overwrite(ours_snap, result.entries, result.overrides)
    repo.apply_snapshot(ours_snap, result.entries, result.overrides, check=False)
    index = repo.load_index()
    index.replace(result.entries)
    index.save()

    if result.conflicts:
        repo.write_merge_state(MergeState(theirs_id, message + "\n", result.conflicts))
        return MergeOutcome("conflict", None, result.conflicts)

    commit = Commit(build_tree(repo.store, result.entries), [ours_id, theirs_id],
                    repo.author(), now_iso(), message)
    commit_id = repo.store.write_object("commit", commit.serialize())
    repo.refs.set_branch(branch, commit_id)
    repo.append_log(ours_id, commit_id, f"merge {target_spec}")
    return MergeOutcome("merged", commit_id)


def abort_merge(repo: Repository) -> None:
    """Throw away an in-progress merge: working tree and index go back to HEAD."""
    if not repo.merge_state().active:
        raise MergeError("no merge in progress")
    head = repo.head_snapshot()
    index = repo.load_index()
    current = index.snapshot()
    for p in sorted(set(current) | set(head)):
        if p in head:
            if repo.working_entry(p, head) != head[p]:
                repo.write_working_file(p, head[p])
        else:
            repo.remove_working_file(p)
    index.replace(head)
    index.save()
    repo.clear_merge_state()
