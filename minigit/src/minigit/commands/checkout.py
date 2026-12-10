from ..operations import checkout_branch
from ..repository import Repository


def register(sub):
    p = sub.add_parser("checkout", help="switch branches (refuses to overwrite uncommitted work)")
    p.add_argument("-b", "--create", action="store_true", help="create the branch and switch to it")
    p.add_argument("branch")
    p.set_defaults(func=run)


def run(args) -> int:
    repo = Repository.find()
    print(checkout_branch(repo, args.branch, create=args.create))
    return 0
