# MiniGit

A small, Git-like version control system written in Python from scratch. It is local and single-user, with no network features. It uses SHA-256 content-addressed storage.

## Install and test

```bash
cd minigit
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest                                              # 70 tests, all in temp directories
minigit --help                                      # or: python -m minigit --help
```

Requires Python 3.10 or newer. The engine uses only the standard library.

## Quick start

```bash
mkdir demo && cd demo
minigit init
echo "hello" > a.txt
minigit add a.txt
minigit commit -m "first"
minigit checkout -b feature
echo "feature work" > b.txt && minigit add b.txt && minigit commit -m "feature"
minigit checkout main
minigit merge feature          # clean merge, creates a two-parent commit
minigit log
minigit fsck                   # Repository OK.
```

## Commands

| Command | What it does |
|---|---|
| `init` | Create `.minigit/` in the current directory (refuses if one exists). |
| `status` | Staged, unstaged, untracked, and unmerged files (compared by content hash). |
| `add <path>...` / `add .` | Stage files or directories. Missing tracked files are staged as deletions. |
| `unstage <path>...` | Reset the index entry to HEAD; files on disk are untouched. |
| `commit -m MSG [--allow-empty]` | Snapshot the index. `-m` is optional when finishing a merge. |
| `log [--oneline] [-n N]` | History, newest first (follows all parents). |
| `show [commit] [-p]` | Metadata plus changed files, and optionally the patch. |
| `diff` / `diff --staged` / `diff A B` | Working vs index, index vs HEAD, or two commits. |
| `branch [name [start]]`, `branch -d name` | List, create, or delete branches. |
| `checkout <branch>`, `checkout -b <name>` | Switch branches and update the working tree. |
| `restore [--source C] [--stage] [-f] <path>...` | Restore files; see the policy below. |
| `reset --soft/--mixed <commit>` | Move the current branch (mixed also resets the index). |
| `tag [name [commit]]` | List tags or create one. |
| `merge <branch>` / `merge --abort` | Three-way merge. |
| `fsck` | Verify hashes, references, and reachability. Never deletes anything. |

Every failure prints `error: ...` to stderr and exits non-zero. Commit IDs can be abbreviated (4 or more hex characters), and branch or tag names are accepted wherever a commit is expected.

## Behaviour decisions

- **Index** is the complete next snapshot. A staged deletion is a path in HEAD that is absent from the index.
- **Safety:** `checkout`, `merge`, and `restore` never silently overwrite work. `checkout` and `merge` refuse when there are *staged* changes, or when local changes or untracked files would be overwritten. Local edits to files that the switch does not touch are carried over.
- **restore** writes the working tree only, from the index by default or from `--source`. `--stage` also updates the index. A file with local modifications (the working copy differs from the index) is refused unless `--force`. A deleted file can always be restored.
- **Merge** finds the best common ancestor. It auto-merges non-overlapping line edits, fast-forwards when possible, and writes `<<<<<<<`/`=======`/`>>>>>>>` markers for conflicts. During a conflicted merge, `add` is refused while markers remain. `commit` is refused until every conflict is staged, and then it creates the two-parent commit.
- **Unsupported (reported or refused, not guessed):** renames (seen as delete + add), merging binary files (always a conflict, ours kept), file-versus-directory clashes (merge is refused), detached HEAD, `reset --hard`.
- **Symlinks** are skipped with a warning. **Empty directories** are not tracked. **Binary files** are stored normally, and `diff` reports "Binary files differ". File mode records the executable bit on POSIX systems.
- **Safe writes:** every file is written to `.minigit/tmp`, fsynced, then atomically renamed. Stale temp files are cleaned on startup. The branch pointer moves only after all objects are written.
- Files are read fully into memory, so very large files are bounded by RAM.

## Layout

```
.minigit/  HEAD  config.json  index.json  objects/ab/cdef...  refs/heads  refs/tags  logs/HEAD  tmp/
src/minigit/  cli.py  commands/ (thin)  repository.py  operations.py  index.py  refs.py
              objects/ (store, tree, commit)  diff_engine.py  merge_engine.py  fsck.py  utils/
```
