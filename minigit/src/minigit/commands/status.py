from ..operations import compute_status
from ..repository import Repository

LABEL = {"added": "new file:", "modified": "modified:", "deleted": "deleted:"}


def register(sub):
    p = sub.add_parser("status", help="show staged, unstaged and untracked files")
    p.set_defaults(func=run)


def run(args) -> int:
    repo = Repository.find()
    st = compute_status(repo)
    print(f"On branch {st.branch}" if st.branch else "HEAD detached")
    if st.unborn:
        print("No commits yet")
    if st.merging:
        print("You are in the middle of a merge.")
    if st.conflicts:
        print("\nUnmerged paths (fix conflicts, then 'minigit add <file>'):")
        for c in st.conflicts:
            print(f"        {c['kind']}: {c['path']}")
    if st.staged:
        print("\nChanges to be committed:")
        for c in st.staged:
            print(f"        {LABEL[c.status]:<10} {c.path}")
    if st.unstaged:
        print("\nChanges not staged for commit:")
        for c in st.unstaged:
            print(f"        {LABEL[c.status]:<10} {c.path}")
    if st.untracked:
        print("\nUntracked files:")
        for p in st.untracked:
            print(f"        {p}")
    for p in st.skipped:
        print(f"warning: skipped '{p}' (symlinks and unsupported names are ignored)")
    if st.clean:
        print("\nnothing to commit, working tree clean")
    return 0
