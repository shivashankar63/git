import sys

from ..diff_engine import diff_snapshots, format_change
from ..errors import MiniGitError
from ..objects.blob import read_blob
from ..operations import iter_history
from ..repository import Repository
from ._common import short

LABEL = {"added": "A", "modified": "M", "deleted": "D"}


def register(sub):
    p = sub.add_parser("log", help="show commit history, newest first")
    p.add_argument("--oneline", action="store_true")
    p.add_argument("-n", "--max-count", type=int, help="limit the number of commits shown")
    p.set_defaults(func=run_log)
    s = sub.add_parser("show", help="show a commit and its changed files")
    s.add_argument("commit", nargs="?", default="HEAD")
    s.add_argument("-p", "--patch", action="store_true", help="also print the line diffs")
    s.set_defaults(func=run_show)


def run_log(args) -> int:
    repo = Repository.find()
    head = repo.refs.head_commit()
    if head is None:
        print("No commits yet.")
        return 0
    shown = 0
    try:
        for cid, commit in iter_history(repo, head):
            if args.max_count is not None and shown >= args.max_count:
                break
            first = commit.message.splitlines()[0] if commit.message else ""
            if args.oneline:
                print(f"{short(cid)} {first}")
            else:
                print(f"commit {short(cid)}")
                if len(commit.parents) > 1:
                    print("Merge: " + " ".join(short(p) for p in commit.parents))
                print(f"Author: {commit.author}\nDate:   {commit.timestamp}\n")
                for line in commit.message.splitlines() or [""]:
                    print(f"    {line}")
                print()
            shown += 1
    except MiniGitError as exc:
        sys.stdout.flush()
        print(f"error: history is damaged: {exc}", file=sys.stderr)
        return 1
    return 0


def run_show(args) -> int:
    repo = Repository.find()
    cid = repo.resolve_commit(args.commit)
    commit = repo.read_commit(cid)
    print(f"commit {cid}")
    if len(commit.parents) > 1:
        print("Merge: " + " ".join(short(p) for p in commit.parents))
    print(f"Author: {commit.author}\nDate:   {commit.timestamp}\n")
    for line in commit.message.splitlines() or [""]:
        print(f"    {line}")
    parent_snap = repo.snapshot_of(commit.parents[0]) if commit.parents else {}
    changes = diff_snapshots(parent_snap, repo.snapshot_of(cid))
    print(f"\n{len(changes)} file(s) changed:")
    for c in changes:
        print(f"  {LABEL[c.status]}  {c.path}")
    if args.patch:
        for c in changes:
            old = read_blob(repo.store, c.old.object_id) if c.old else None
            new = read_blob(repo.store, c.new.object_id) if c.new else None
            print()
            print(format_change(c, old, new), end="")
    return 0
