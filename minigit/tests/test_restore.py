def test_restore_from_earlier_commit(p):
    p.commit("a.txt", "v1\n")
    first = p.head()
    p.commit("a.txt", "v2\n")
    p.ok("restore", "--source", first, "a.txt")
    assert p.read("a.txt") == "v1\n"
    assert "modified:" in p.ok("status")  # working tree only; index untouched


def test_restore_with_stage_updates_index(p):
    p.commit("a.txt", "v1\n")
    first = p.head()
    p.commit("a.txt", "v2\n")
    p.ok("restore", "--source", first, "--stage", "a.txt")
    assert "Changes to be committed" in p.ok("status")


def test_restore_refuses_local_changes_without_force(p):
    p.commit("a.txt", "v1\n")
    p.write("a.txt", "precious\n")
    assert "--force" in p.fail("restore", "a.txt")
    assert p.read("a.txt") == "precious\n"
    p.ok("restore", "--force", "a.txt")
    assert p.read("a.txt") == "v1\n"


def test_restore_deleted_file_and_directory(p):
    p.commit("d/a.txt", "a\n")
    p.commit("d/b.txt", "b\n")
    (p.root / "d" / "a.txt").unlink()
    (p.root / "d" / "b.txt").unlink()
    p.ok("restore", "d")
    assert p.read("d/a.txt") == "a\n" and p.read("d/b.txt") == "b\n"


def test_restore_unknown_path(p):
    p.commit("a.txt", "1\n")
    assert "did not match" in p.fail("restore", "zzz.txt")


def test_reset_soft_and_mixed(p):
    p.commit("a.txt", "1\n")
    first = p.head()
    p.commit("a.txt", "2\n")
    p.ok("reset", "--soft", first)
    assert p.head() == first
    assert "Changes to be committed" in p.ok("status")  # index kept
    p.ok("reset", "--mixed", first)
    out = p.ok("status")
    assert "Changes to be committed" not in out and "Changes not staged" in out
    assert p.read("a.txt") == "2\n"  # working file kept


def test_tag(p):
    p.commit("a.txt", "1\n")
    p.ok("tag", "v1")
    assert "v1" in p.ok("tag")
    assert "already exists" in p.fail("tag", "v1")
    p.commit("a.txt", "2\n")
    p.ok("restore", "--source", "v1", "a.txt")
    assert p.read("a.txt") == "1\n"
