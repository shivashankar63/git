from ..diff_engine import Change, diff_snapshots, format_change
from ..errors import MiniGitError
from ..objects.blob import read_blob
from ..repository import Repository


def register(sub):
    p = sub.add_parser("diff", help="show changes (unstaged, --staged, or between two commits)")
    p.add_argument("--staged", "--cached", action="store_true", help="index compared with HEAD")
    p.add_argument("commits", nargs="*", metavar="commit", help="two commits to compare")
    p.set_defaults(func=run)


def run(args) -> int:
    repo = Repository.find()
    if len(args.commits) not in (0, 2):
        raise MiniGitError("diff takes either no commit or exactly two commits")
    if args.commits:
        if args.staged:
            raise MiniGitError("--staged cannot be combined with commits")
        a, b = (repo.resolve_commit(c) for c in args.commits)
        changes = diff_snapshots(repo.snapshot_of(a), repo.snapshot_of(b))
        read_new = lambda c: read_blob(repo.store, c.new.object_id)
    elif args.staged:
        changes = diff_snapshots(repo.head_snapshot(), repo.load_index().snapshot())
        read_new = lambda c: read_blob(repo.store, c.new.object_id)
    else:
        index = repo.load_index().snapshot()
        changes = []
        for path, entry in sorted(index.items()):
            current = repo.working_entry(path, index)
            if current is None:
                changes.append(Change(path, "deleted", entry, None))
            elif current != entry:
                changes.append(Change(path, "modified", entry, current))
        read_new = lambda c: repo.read_working_bytes(c.path)
    if not changes:
        return 0
    for change in changes:
        old = read_blob(repo.store, change.old.object_id) if change.old else None
        new = read_new(change) if change.new else None
        print(format_change(change, old, new), end="")
    return 0
