import json


def index_paths(p):
    data = json.loads((p.root / ".minigit" / "index.json").read_text())
    return [e["path"] for e in data["entries"]]


def test_add_file_and_nested_directory(p):
    p.write("a.txt", "a\n")
    p.write("src/deep/b.txt", "b\n")
    p.write("src/c.txt", "c\n")
    p.ok("add", "a.txt")
    assert index_paths(p) == ["a.txt"]
    p.ok("add", "src")
    assert index_paths(p) == ["a.txt", "src/c.txt", "src/deep/b.txt"]


def test_add_only_one_of_several_modified(p):
    p.commit("one.txt", "1\n")
    p.commit("two.txt", "2\n")
    p.write("one.txt", "1 changed\n")
    p.write("two.txt", "2 changed\n")
    p.ok("add", "one.txt")
    out = p.ok("status")
    staged, _, unstaged = out.partition("Changes not staged")
    assert "one.txt" in staged and "two.txt" not in staged
    assert "two.txt" in unstaged


def test_stage_and_unstage_deletion(p):
    p.commit("a.txt", "a\n")
    (p.root / "a.txt").unlink()
    p.ok("add", "a.txt")
    assert "deleted:" in p.ok("status").split("Changes not staged")[0]
    p.ok("unstage", "a.txt")
    out = p.ok("status")
    assert "Changes to be committed" not in out and "Changes not staged" in out


def test_unstage_new_file_keeps_it_on_disk(p):
    p.write("n.txt", "n\n")
    p.ok("add", "n.txt")
    p.ok("unstage", "n.txt")
    assert (p.root / "n.txt").exists()
    assert "Untracked files" in p.ok("status")


def test_readd_updates_entry(p):
    p.write("a.txt", "v1\n")
    p.ok("add", "a.txt")
    p.write("a.txt", "v2\n")
    assert "update: a.txt" in p.ok("add", "a.txt")


def test_paths_outside_repo_and_minigit_rejected(p):
    assert "outside" in p.fail("add", "../elsewhere.txt")
    assert "did not match" in p.fail("add", "nope.txt")
    assert "inside .minigit" in p.fail("add", ".minigit/HEAD")


def test_filenames_with_spaces_and_dot_add_ignores_minigit(p):
    p.write("my file.txt", "s\n")
    p.write("dir with space/in side.txt", "s\n")
    p.ok("add", ".")
    assert index_paths(p) == ["dir with space/in side.txt", "my file.txt"]
