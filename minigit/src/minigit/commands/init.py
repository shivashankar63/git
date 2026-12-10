from pathlib import Path

from ..repository import Repository


def register(sub):
    p = sub.add_parser("init", help="create an empty repository in the current directory")
    p.set_defaults(func=run)


def run(args) -> int:
    repo = Repository.init(Path.cwd())
    print(f"Initialized empty MiniGit repository in {repo.gitdir}")
    return 0
