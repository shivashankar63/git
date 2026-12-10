"""Repository integrity check. Read-only: it never deletes or repairs anything."""

from dataclasses import dataclass, field

from .errors import MiniGitError
from .objects.commit import Commit
from .objects.tree import parse_tree
from .repository import Repository
from .utils.hashing import is_valid_object_id


@dataclass
class FsckReport:
    errors: list[str] = field(default_factory=list)
    unreachable: list[tuple[str, str]] = field(default_factory=list)  # (id, kind)
    reachable_count: int = 0

    @property
    def ok(self) -> bool:
        return not self.errors


def run_fsck(repo: Repository) -> FsckReport:
    report = FsckReport()
    store = repo.store
    reachable: set[str] = set()

    def load(oid: str, expected: str, why: str):
        """Read + verify one object; record an error and return None on any problem."""
        if not is_valid_object_id(oid):
            report.errors.append(f"{why}: malformed object ID {oid!r}")
            return None
        try:
            kind, data = store.read_object(oid)
        except MiniGitError as exc:
            report.errors.append(f"{why}: {exc}")
            return None
        if kind != expected:
            report.errors.append(f"{why}: object {oid} is a {kind}, expected a {expected}")
            return None
        return data

    def walk_tree(tree_id: str, why: str) -> None:
        stack = [(tree_id, why)]
        while stack:
            oid, reason = stack.pop()
            if oid in reachable:
                continue
            data = load(oid, "tree", reason)
            if data is None:
                continue
            reachable.add(oid)
            try:
                entries = parse_tree(data)
            except MiniGitError as exc:
                report.errors.append(f"tree {oid}: {exc}")
                continue
            for e in entries:
                child_why = f"tree {oid[:10]} entry '{e.name}'"
                if e.type == "tree":
                    stack.append((e.object_id, child_why))
                elif e.object_id not in reachable:
                    if load(e.object_id, "blob", child_why) is not None:
                        reachable.add(e.object_id)

    def walk_commit(commit_id: str, why: str) -> None:
        stack = [(commit_id, why)]
        while stack:
            oid, reason = stack.pop()
            if oid in reachable:
                continue
            data = load(oid, "commit", reason)
            if data is None:
                continue
            reachable.add(oid)
            try:
                commit = Commit.parse(data)
            except MiniGitError as exc:
                report.errors.append(f"commit {oid}: {exc}")
                continue
            walk_tree(commit.tree, f"commit {oid[:10]} tree")
            for parent in commit.parents:
                stack.append((parent, f"commit {oid[:10]} parent"))

    # references
    roots: list[tuple[str, str]] = []
    try:
        head = repo.refs.read_head()
        if head.branch is None:
            roots.append((head.commit, "HEAD"))
    except MiniGitError as exc:
        report.errors.append(str(exc))
    for kind, names, getter in (("branch", repo.refs.list_branches(), repo.refs.branch_commit),
                                ("tag", repo.refs.list_tags(), repo.refs.tag_commit)):
        for name in names:
            try:
                cid = getter(name)
            except MiniGitError as exc:
                report.errors.append(str(exc))
                continue
            if cid:
                roots.append((cid, f"{kind} '{name}'"))
    for cid, why in roots:
        walk_commit(cid, why)

    # index must reference existing blobs
    try:
        for path, entry in repo.load_index().snapshot().items():
            if load(entry.object_id, "blob", f"index entry '{path}'") is not None:
                reachable.add(entry.object_id)
    except MiniGitError as exc:
        report.errors.append(str(exc))

    # everything on disk: verify names, and list what nothing points to
    for oid in store.iter_object_ids():
        if not is_valid_object_id(oid):
            report.errors.append(f"stray file in object store: {oid}")
        elif oid not in reachable:
            try:
                kind, _ = store.read_object(oid)
                report.unreachable.append((oid, kind))
            except MiniGitError as exc:
                report.errors.append(f"unreachable object is damaged: {exc}")
    report.reachable_count = len(reachable)
    return report
