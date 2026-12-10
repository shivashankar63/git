def test_branch_does_not_duplicate_objects(p):
    p.commit("a.txt", "hi\n")
    before = p.objects()
    p.ok("branch", "feature")
    assert p.objects() == before
    assert "feature" in p.ok("branch") and "* main" in p.ok("branch")


def test_switch_between_independent_branches(p):
    p.commit("base.txt", "base\n")
    p.ok("checkout", "-b", "feature")
    p.commit("feat.txt", "feature\n")
    assert (p.root / "feat.txt").exists()
    p.ok("checkout", "main")
    assert not (p.root / "feat.txt").exists()
    assert (p.root / "base.txt").exists()
    p.ok("checkout", "feature")
    assert p.read("feat.txt") == "feature\n"
    assert "working tree clean" in p.ok("status")


def test_checkout_removes_empty_directories(p):
    p.commit("keep.txt", "k\n")
    p.ok("checkout", "-b", "f")
    p.commit("deep/er/x.txt", "x\n")
    p.ok("checkout", "main")
    assert not (p.root / "deep").exists()


def test_checkout_refuses_to_overwrite_uncommitted_work(p):
    p.commit("a.txt", "main\n")
    p.ok("checkout", "-b", "f")
    p.commit("a.txt", "feature\n")
    p.ok("checkout", "main")
    p.write("a.txt", "my unsaved work\n")
    out = p.fail("checkout", "f")
    assert "a.txt" in out and "uncommitted" in out
    assert p.read("a.txt") == "my unsaved work\n"
    assert "* main" in p.ok("branch")


def test_checkout_refuses_to_overwrite_untracked_file(p):
    p.commit("a.txt", "1\n")
    p.ok("checkout", "-b", "f")
    p.commit("new.txt", "tracked on f\n")
    p.ok("checkout", "main")
    p.write("new.txt", "untracked here\n")
    assert "untracked" in p.fail("checkout", "f")
    assert p.read("new.txt") == "untracked here\n"


def test_unrelated_local_changes_carry_over(p):
    p.commit("a.txt", "1\n")
    p.commit("b.txt", "1\n")
    p.ok("checkout", "-b", "f")
    p.commit("c.txt", "c\n")
    p.ok("checkout", "main")
    p.write("a.txt", "local edit\n")
    p.ok("checkout", "f")
    assert p.read("a.txt") == "local edit\n"


def test_checkout_refuses_staged_changes(p):
    p.commit("a.txt", "1\n")
    p.ok("branch", "other")
    p.write("a.txt", "2\n")
    p.ok("add", "a.txt")
    assert "staged" in p.fail("checkout", "other")


def test_branch_errors(p):
    p.commit("a.txt", "1\n")
    p.ok("branch", "x")
    assert "already exists" in p.fail("branch", "x")
    assert "invalid" in p.fail("branch", "bad..name")
    assert "does not exist" in p.fail("checkout", "nope")
    assert "cannot delete" in p.fail("branch", "-d", "main")
    p.ok("branch", "-d", "x")


def test_checkout_new_branch_on_unborn_repo(p):
    p.ok("checkout", "-b", "dev")
    p.commit("a.txt", "1\n")
    assert "* dev" in p.ok("branch")


def test_branch_before_first_commit_fails(p):
    assert "first commit" in p.fail("branch", "x")
