from ..operations import create_branch, create_tag, delete_branch
from ..repository import Repository
from ._common import short


def register(sub):
    b = sub.add_parser("branch", help="list, create or delete branches")
    b.add_argument("name", nargs="?")
    b.add_argument("start", nargs="?", help="commit/branch to start from (default: HEAD)")
    b.add_argument("-d", "--delete", action="store_true", help="delete the named branch")
    b.set_defaults(func=run_branch)
    t = sub.add_parser("tag", help="list tags, or create one at the current commit")
    t.add_argument("name", nargs="?")
    t.add_argument("commit", nargs="?", help="commit to tag (default: HEAD)")
    t.set_defaults(func=run_tag)


def run_branch(args) -> int:
    repo = Repository.find()
    if args.delete:
        if not args.name:
            print("error: branch name required with -d", file=__import__("sys").stderr)
            return 2
        delete_branch(repo, args.name)
        print(f"Deleted branch {args.name}")
    elif args.name:
        cid = create_branch(repo, args.name, args.start)
        print(f"Created branch '{args.name}' at {short(cid)}")
    else:
        current = repo.refs.current_branch()
        names = repo.refs.list_branches()
        if current and current not in names:
            names = sorted(names + [current])  # unborn current branch
        if not names:
            print("No branches yet.")
        for name in names:
            print(f"{'*' if name == current else ' '} {name}")
    return 0


def run_tag(args) -> int:
    repo = Repository.find()
    if args.name:
        cid = create_tag(repo, args.name, args.commit)
        print(f"Created tag '{args.name}' at {short(cid)}")
    else:
        for name in repo.refs.list_tags():
            print(name)
    return 0
