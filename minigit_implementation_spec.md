# MiniGit --- Implementation Specification

A CLI-based, Git-like version control system built from scratch.

**Language:** Python\
**CLI:** `argparse` or `Typer`\
**Testing:** `pytest`\
**Hashing:** SHA-256\
**Initial scope:** Local repository; single developer; no remote
hosting.

------------------------------------------------------------------------

## 1. Project Goal

Build a command-line application named `minigit` that can:

-   Initialize a repository.
-   Track files and directories.
-   Stage selected changes.
-   Create and inspect commits.
-   Compare file versions.
-   Create and switch branches.
-   Restore previous versions.
-   Merge branches and report conflicts.
-   Validate repository object integrity.

Do not build a GitHub-like website. The CLI and version-control engine
are the product.

## 2. CLI Commands and Expected Behaviour

  -----------------------------------------------------------------------------------
  Command                                         Behaviour
  ----------------------------------------------- -----------------------------------
  `minigit init`                                  Create a `.minigit` repository in
                                                  the current directory.

  `minigit status`                                Show staged, unstaged, untracked,
                                                  and deleted files.

  `minigit add <path>`                            Stage a file or directory.

  `minigit add .`                                 Stage all supported changes below
                                                  the current directory.

  `minigit unstage <path>`                        Remove a path from the staging area
                                                  without changing its files.

  `minigit commit -m "message"`                   Create a snapshot and move the
                                                  current branch reference.

  `minigit log`                                   Display commit history from newest
                                                  to oldest.

  `minigit show <commit-id>`                      Display commit metadata and its
                                                  changed files.

  `minigit diff`                                  Show unstaged changes.

  `minigit diff --staged`                         Show staged changes against the
                                                  current commit.

  `minigit diff <commit-a> <commit-b>`            Compare two committed snapshots.

  `minigit branch`                                List branches.

  `minigit branch <name>`                         Create a branch at the current
                                                  commit.

  `minigit checkout <branch>`                     Switch to a branch and update the
                                                  working directory.

  `minigit checkout -b <name>`                    Create and switch to a new branch.

  `minigit merge <branch>`                        Merge the named branch into the
                                                  current branch.

  `minigit restore <path>`                        Restore a file from the index or
                                                  current commit, according to
                                                  documented options.

  `minigit restore --source <commit-id> <path>`   Restore a file from a selected
                                                  commit.

  `minigit reset --soft <commit-id>`              Move the current branch reference
                                                  while keeping the index and working
                                                  tree.

  `minigit reset --mixed <commit-id>`             Move the branch reference and reset
                                                  the index; keep working files.

  `minigit tag <name>`                            Create a tag at the current commit.

  `minigit fsck`                                  Check object hashes, references,
                                                  and repository consistency.
  -----------------------------------------------------------------------------------

### CLI conventions

-   Print a useful success or error message for every command.
-   Return a non-zero exit code on failure.
-   Never silently overwrite uncommitted work.
-   Validate paths and commit IDs before changing repository state.
-   Support paths containing spaces.
-   Ignore the `.minigit/` directory during file scans.
-   Define and document behaviour for symlinks, empty directories, and
    binary files.

------------------------------------------------------------------------

## 3. Repository Layout

A project initialized with MiniGit should look like:

``` text
sample-project/
├── src/
│   └── main.py
├── README.md
└── .minigit/
    ├── HEAD
    ├── config.json
    ├── index.json
    ├── objects/
    │   ├── a1/
    │   │   └── <remaining-hash>
    │   └── b2/
    │       └── <remaining-hash>
    ├── refs/
    │   ├── heads/
    │   │   ├── main
    │   │   └── feature
    │   └── tags/
    ├── logs/
    └── tmp/
```

### Storage rules

-   `objects/`: immutable blob, tree, and commit objects.
-   `index.json`: staging-area entries.
-   `HEAD`: current branch reference, or detached commit ID if detached
    checkout is supported.
-   `refs/heads/`: one file per branch; each contains a commit ID.
-   `refs/tags/`: one file per tag; each contains a commit ID.
-   `config.json`: repository format/version and configuration.
-   `logs/`: optional reference movement history.
-   `tmp/`: temporary files used for safe writes; clean up abandoned
    temporary files on startup.

Use a two-character hash prefix as the object directory and the
remaining hash as the filename.

------------------------------------------------------------------------

## 4. Object Model

Implement three required object types.

### 4.1 Blob

Stores raw file content.

``` text
Blob
- content: bytes
- object_id: SHA256(canonical_object_bytes)
```

Use a deterministic object encoding. For example:

``` text
blob <content-length>\0<content-bytes>
```

Hash the complete encoded object, not only an arbitrary in-memory
representation.

### 4.2 Tree

Stores a directory listing. Each entry should contain:

``` json
{
  "name": "main.py",
  "type": "blob",
  "mode": "100644",
  "object_id": "blob-hash"
}
```

A directory entry points to another tree object. Sort entries by name
before serializing so identical directory structures produce identical
object IDs.

### 4.3 Commit

Stores a snapshot reference and history metadata.

``` json
{
  "tree": "root-tree-hash",
  "parents": ["parent-commit-hash"],
  "author": "Developer",
  "timestamp": "ISO-8601 timestamp",
  "message": "Initial commit"
}
```

The first commit has an empty parent list. A normal commit has one
parent. A merge commit has two parents.

Serialize deterministically before hashing and storing.

### Object-store API

Implement these operations:

``` python
write_object(object_type: str, data: bytes) -> str
read_object(object_id: str) -> tuple[str, bytes]
object_exists(object_id: str) -> bool
verify_object(object_id: str) -> bool
```

Requirements:

-   Objects are immutable.
-   Identical content must resolve to the same object ID.
-   Verify the hash when reading an object.
-   Reject malformed IDs and missing objects with clear errors.
-   Write through a temporary file and atomic rename where supported.

------------------------------------------------------------------------

## 5. Staging Area / Index

The index records what the next commit should contain.

Suggested entry:

``` json
{
  "path": "src/main.py",
  "object_id": "blob-hash",
  "mode": "100644",
  "stage": 0
}
```

Implementation requirements:

-   `add <file>` reads the file and stores a blob.
-   `add <directory>` recursively stages supported files.
-   `add .` stages all changes under the current directory.
-   Stage deletions explicitly, using a deletion entry or an equivalent
    well-defined representation.
-   Re-adding a file updates its index entry.
-   `unstage <path>` removes its index entry or restores the entry from
    `HEAD`.
-   The index must be deterministic and persisted after each successful
    staging operation.
-   Do not include `.minigit/` in the index.

For the first version, JSON is acceptable for the index. Keep the index
API independent of its serialization format.

------------------------------------------------------------------------

## 6. Command Implementation Requirements

### `init`

1.  Find the current working directory.
2.  Reject initialization if a repository already exists, unless an
    explicit reinitialization policy is implemented.
3.  Create the repository directories.
4.  Create `HEAD` pointing to `refs/heads/main`.
5.  Create the initial `main` reference in an unborn state.
6.  Create an empty index and configuration.

### `status`

Compare three states:

1.  `HEAD` snapshot.
2.  Staging index.
3.  Current working directory.

Report at least:

-   Staged additions, modifications, and deletions.
-   Unstaged modifications and deletions.
-   Untracked files.

Do not rely only on modification timestamps for correctness. Use content
hashes when determining whether file content differs.

### `add`

1.  Validate the path.
2.  Resolve it relative to the repository root.
3.  Reject paths outside the repository.
4.  Read file bytes.
5.  Write or reuse the corresponding blob.
6.  Update the index entry.
7.  Persist the index safely.

### `commit`

1.  Reject an empty commit unless an explicit `--allow-empty` option is
    implemented.
2.  Build tree objects from the index.
3.  Read the current branch's parent commit, if one exists.
4.  Create a commit object.
5.  Store the commit object.
6.  Atomically update the current branch reference.
7.  Refresh the index to represent the new committed snapshot.
8.  Print the new commit ID and message.

Important: do not update the branch reference until all objects required
by the commit have been written successfully.

### `log` and `show`

-   `log` follows parent links from the current commit.
-   Display abbreviated ID, author, date, and message.
-   `show` displays full metadata and a summary of file changes.
-   Detect missing or malformed parent objects instead of crashing.

### `diff`

Implement a readable line-based diff for text files.

-   Compare working files with the index for unstaged diff.
-   Compare the index with `HEAD` for staged diff.
-   Compare two commit trees for commit-to-commit diff.
-   Clearly identify added, modified, and deleted files.
-   Detect binary files and report that a textual diff is unavailable.

### `branch` and `checkout`

-   A branch is a named reference containing a commit ID.
-   Creating a branch must not duplicate the repository snapshot.
-   `HEAD` identifies the active branch.
-   Checkout updates the working directory and index to the selected
    branch's snapshot.
-   Refuse checkout if it would overwrite uncommitted changes.
-   Handle files that exist only on the old branch by removing them only
    when safe.
-   Implement detached HEAD only as an optional extension.

### `restore`

-   Restore the selected file from the specified source snapshot.
-   Update the working file without changing unrelated files.
-   Define whether the command also updates the index; make the default
    explicit.
-   Refuse to overwrite local modifications unless the user supplies a
    deliberate force option.

### `merge`

Implement a three-way merge.

1.  Resolve the current branch commit and target branch commit.
2.  Find their best common ancestor.
3.  Compare base-to-current and base-to-target changes.
4.  Apply non-overlapping changes automatically.
5.  Detect overlapping edits and report conflicts.
6.  Write conflict markers for supported text conflicts, or save
    conflict details separately.
7.  Require the user to resolve conflicts and stage the resolved files.
8.  Create a merge commit with two parents after all conflicts are
    resolved.

Initial merge scope:

-   Support text files.
-   Support simple line-based changes.
-   Handle add/add, modify/modify, delete/modify, and rename cases only
    if explicitly implemented.
-   Document unsupported cases.
-   Never create a merge commit while unresolved conflicts remain.

### `fsck`

-   Read every reachable object.
-   Recalculate and verify object hashes.
-   Check that trees reference existing objects.
-   Check that commits reference existing trees and parent commits.
-   Check that branch and tag references point to valid commits.
-   Report unreachable objects separately; do not delete them during
    `fsck`.

------------------------------------------------------------------------

## 7. Recommended Source Structure

``` text
minigit/
├── pyproject.toml
├── README.md
├── src/
│   └── minigit/
│       ├── __init__.py
│       ├── cli.py
│       ├── repository.py
│       ├── errors.py
│       ├── commands/
│       │   ├── init.py
│       │   ├── status.py
│       │   ├── add.py
│       │   ├── commit.py
│       │   ├── log.py
│       │   ├── diff.py
│       │   ├── branch.py
│       │   ├── checkout.py
│       │   ├── restore.py
│       │   └── merge.py
│       ├── objects/
│       │   ├── base.py
│       │   ├── blob.py
│       │   ├── tree.py
│       │   ├── commit.py
│       │   └── store.py
│       ├── index.py
│       ├── refs.py
│       ├── diff_engine.py
│       ├── merge_engine.py
│       └── utils/
│           ├── hashing.py
│           ├── paths.py
│           └── atomic_write.py
└── tests/
    ├── test_init.py
    ├── test_objects.py
    ├── test_index.py
    ├── test_status.py
    ├── test_commit.py
    ├── test_diff.py
    ├── test_branch_checkout.py
    ├── test_restore.py
    ├── test_merge.py
    └── test_fsck.py
```

Keep command handlers thin. Put version-control rules in the core
modules so they can be tested without invoking the CLI.

------------------------------------------------------------------------

## 8. Implementation Milestones

  -----------------------------------------------------------------------
  Milestone               Work                    Completion test
  ----------------------- ----------------------- -----------------------
  M1                      CLI skeleton and `init` Repository structure is
                                                  created correctly.

  M2                      Hashing and blob store  Store, retrieve,
                                                  deduplicate, and verify
                                                  blobs.

  M3                      Trees and commits       Create snapshots and
                                                  reconstruct directory
                                                  contents.

  M4                      Index, `add`, and       Stage selected files
                          `status`                and report all change
                                                  states.

  M5                      `commit`, `log`, and    Create and inspect
                          `show`                  commit history.

  M6                      `diff` and `restore`    Compare and recover
                                                  file versions.

  M7                      Branches and checkout   Maintain independent
                                                  branch histories
                                                  safely.

  M8                      Three-way merge         Merge independent
                                                  changes and detect
                                                  conflicts.

  M9                      Integrity and           `fsck`, crash-safe
                          reliability             writes, and edge-case
                                                  tests.

  M10                     Documentation and demo  A new user can install
                                                  and use MiniGit from
                                                  the README.
  -----------------------------------------------------------------------

**Estimated effort:** 5--8 weeks at approximately 12--15 focused hours
per week for the core implementation. Merge and recovery may require
additional time.

------------------------------------------------------------------------

## 9. Testing Requirements

Use temporary directories so tests never modify the developer's real
projects.

At minimum, test these scenarios:

-   Initialize a repository twice.
-   Add one file and a nested directory.
-   Add only one of several modified files.
-   Stage and unstage a deletion.
-   Commit an empty repository.
-   Create multiple commits and inspect history.
-   Modify a file and verify `status` and `diff`.
-   Restore a file from an earlier commit.
-   Create two branches and switch between them.
-   Confirm that branch creation does not duplicate all objects.
-   Merge changes to separate files.
-   Detect conflicting changes to the same lines.
-   Refuse checkout when uncommitted work would be lost.
-   Detect a corrupted object.
-   Handle missing objects and invalid references.
-   Recover cleanly from an interrupted write where practical.

Also test filenames with spaces, nested folders, empty files, binary
files, and large files.

------------------------------------------------------------------------

## 10. Definition of Done

The core project is complete when a user can:

1.  Initialize a repository.
2.  Track files and stage selected changes.
3.  Commit snapshots and inspect history.
4.  Compare staged, unstaged, and committed changes.
5.  Create branches and switch between them safely.
6.  Restore previous file versions.
7.  Merge branches with automatic handling of non-conflicting changes.
8.  Resolve and complete a conflicting merge.
9.  Verify object and repository integrity.
10. Follow the README to install, run, and test the application.

### Explicitly out of scope for the first release

-   Git wire protocol compatibility.
-   Push, pull, fetch, and clone over a network.
-   GitHub-style hosting, accounts, pull requests, or code review.
-   Submodules, worktrees, Git LFS, hooks, and advanced merge
    strategies.
-   Full compatibility with Git's binary object and packfile formats.

Build the local version-control engine correctly first. Remote
collaboration and advanced storage can be separate milestones.
