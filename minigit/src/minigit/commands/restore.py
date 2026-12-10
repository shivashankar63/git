from ..operations import reset, restore_paths
from ..repository import Repository
from ._common import open_repo_with_paths, short


def register(sub):
    r = sub.add_parser(
        "restore",
        help="restore files into the working tree (from the index, or --source <commit>)",
        description=("Default source is the index; the index itself is NOT changed unless --stage is given. "
                     "Files with local modifications are only overwritten with --force."))
    r.add_argument("--source", metavar="COMMIT", help="restore from this commit instead of the index")
    r.add_argument("--stage", action="store_true", help="also update the index entry")
    r.add_argument("-f", "--force", action="store_true", help="overwrite local modifications")
    r.add_argument("paths", nargs="+")
    r.set_defaults(func=run_restore)

    s = sub.add_parser("reset", help="move the current branch to a commit")
    mode = s.add_mutually_exclusive_group()
    mode.add_argument("--soft", action="store_true", help="move the branch only; keep index and files")
    mode.add_argument("--mixed", action="store_true", help="move the branch and reset the index (default)")
    s.add_argument("commit")
    s.set_defaults(func=run_reset)


def run_restore(args) -> int:
    repo, rels = open_repo_with_paths(args.paths)
    done = restore_paths(repo, rels, args.source, args.force, args.stage)
    if not done:
        print("Nothing to restore; files already match.")
    for path in done:
        print(f"restored: {path}")
    return 0


def run_reset(args) -> int:
    repo = Repository.find()
    mode = "soft" if args.soft else "mixed"
    cid = reset(repo, args.commit, mode)
    print(f"Branch '{repo.refs.current_branch()}' is now at {short(cid)} ({mode} reset)")
    return 0
