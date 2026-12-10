import sys

from ..merge_engine import abort_merge, perform_merge
from ..repository import Repository
from ._common import short


def register(sub):
    p = sub.add_parser("merge", help="merge a branch into the current branch")
    p.add_argument("branch", nargs="?")
    p.add_argument("--abort", action="store_true", help="abandon a merge that has conflicts")
    p.set_defaults(func=run)


def run(args) -> int:
    repo = Repository.find()
    if args.abort:
        abort_merge(repo)
        print("Merge aborted; working tree and index restored to HEAD.")
        return 0
    if not args.branch:
        print("error: name the branch to merge (or use --abort)", file=sys.stderr)
        return 2
    outcome = perform_merge(repo, args.branch)
    if outcome.kind == "up-to-date":
        print("Already up to date.")
    elif outcome.kind == "fast-forward":
        print(f"Fast-forward to {short(outcome.commit_id)}")
    elif outcome.kind == "merged":
        print(f"Merge made: {short(outcome.commit_id)}")
    else:
        for c in outcome.conflicts:
            print(f"CONFLICT ({c['kind']}): {c['path']}")
        print("Automatic merge failed. Edit the files above, run 'minigit add <file>' for each,"
              "\nthen 'minigit commit' to finish (or 'minigit merge --abort').")
        return 1
    return 0
