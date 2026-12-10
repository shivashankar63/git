from ..fsck import run_fsck
from ..repository import Repository


def register(sub):
    p = sub.add_parser("fsck", help="verify object hashes, references and consistency")
    p.set_defaults(func=run)


def run(args) -> int:
    repo = Repository.find()
    report = run_fsck(repo)
    for err in report.errors:
        print(f"error: {err}")
    for oid, kind in report.unreachable:
        print(f"unreachable {kind}: {oid}")
    print(f"Checked {report.reachable_count} reachable object(s); "
          f"{len(report.unreachable)} unreachable; {len(report.errors)} error(s).")
    if report.ok:
        print("Repository OK.")
        return 0
    print("Repository has problems.")
    return 1
