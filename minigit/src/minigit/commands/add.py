from ..operations import stage_paths, unstage_paths
from ._common import open_repo_with_paths


def register(sub):
    p = sub.add_parser("add", help="stage files or directories ('add .' stages everything below)")
    p.add_argument("paths", nargs="+")
    p.set_defaults(func=run_add)
    u = sub.add_parser("unstage", help="remove paths from the staging area (files are untouched)")
    u.add_argument("paths", nargs="+")
    u.set_defaults(func=run_unstage)


def run_add(args) -> int:
    repo, rels = open_repo_with_paths(args.paths)
    actions = stage_paths(repo, rels)
    if not actions:
        print("Nothing new to stage.")
    for action, path in actions:
        print(f"{action}: {path}")
    return 0


def run_unstage(args) -> int:
    repo, rels = open_repo_with_paths(args.paths)
    done = unstage_paths(repo, rels)
    if not done:
        print("Nothing was staged for those paths.")
    for path in done:
        print(f"unstaged: {path}")
    return 0
