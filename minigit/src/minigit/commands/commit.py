from ..operations import create_commit
from ..repository import Repository
from ._common import short


def register(sub):
    p = sub.add_parser("commit", help="record the staged snapshot")
    p.add_argument("-m", "--message", help="commit message (optional when finishing a merge)")
    p.add_argument("--allow-empty", action="store_true", help="allow a commit with no changes")
    p.set_defaults(func=run)


def run(args) -> int:
    repo = Repository.find()
    commit_id = create_commit(repo, args.message, args.allow_empty)
    branch = repo.refs.current_branch()
    message = repo.read_commit(commit_id).message.splitlines()[0]
    print(f"[{branch} {short(commit_id)}] {message}")
    return 0
