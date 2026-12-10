from minigit.merge_engine import merge_lines


def lines(s):
    return s.splitlines(keepends=True)


def test_merge_lines_clean_and_conflict():
    base = lines("a\nb\nc\nd\ne\n")
    merged, bad = merge_lines(base, lines("A\nb\nc\nd\ne\n"), lines("a\nb\nc\nd\nE\n"), "o", "t")
    assert not bad and "".join(merged) == "A\nb\nc\nd\nE\n"
    merged, bad = merge_lines(base, lines("a\nX\nc\nd\ne\n"), lines("a\nY\nc\nd\ne\n"), "o", "t")
    assert bad
    text = "".join(merged)
    assert "<<<<<<< o\nX\n=======\nY\n>>>>>>> t\n" in text


def two_branches(p):
    p.commit("shared.txt", "l1\nl2\nl3\nl4\nl5\n", "base")
    p.ok("checkout", "-b", "feature")
    return p


def test_merge_separate_files(p):
    two_branches(p)
    p.commit("feat.txt", "f\n", "feature file")
    p.ok("checkout", "main")
    p.commit("main.txt", "m\n", "main file")
    out = p.ok("merge", "feature")
    assert "Merge made" in out
    assert p.read("feat.txt") == "f\n" and p.read("main.txt") == "m\n"
    log = p.ok("log")
    assert "Merge:" in log
    assert "working tree clean" in p.ok("status")
    assert "OK" in p.ok("fsck")


def test_merge_non_overlapping_edits_same_file(p):
    two_branches(p)
    p.commit("shared.txt", "l1\nl2\nl3\nl4\nFEATURE\n")
    p.ok("checkout", "main")
    p.commit("shared.txt", "MAIN\nl2\nl3\nl4\nl5\n")
    p.ok("merge", "feature")
    assert p.read("shared.txt") == "MAIN\nl2\nl3\nl4\nFEATURE\n"


def test_fast_forward_and_up_to_date(p):
    two_branches(p)
    p.commit("f.txt", "f\n")
    p.ok("checkout", "main")
    assert "Fast-forward" in p.ok("merge", "feature")
    assert (p.root / "f.txt").exists()
    assert "up to date" in p.ok("merge", "feature")


def test_conflict_detected_resolved_and_committed(p):
    two_branches(p)
    p.commit("shared.txt", "l1\nFEATURE\nl3\nl4\nl5\n")
    p.ok("checkout", "main")
    p.commit("shared.txt", "l1\nMAIN\nl3\nl4\nl5\n")
    code, out, _ = p.mg("merge", "feature")
    assert code == 1 and "CONFLICT" in out and "shared.txt" in out
    text = p.read("shared.txt")
    assert "<<<<<<< main" in text and "MAIN" in text and "FEATURE" in text and ">>>>>>> feature" in text
    assert "Unmerged" in p.ok("status")
    # cannot commit while unresolved, cannot mark resolved with markers left in
    assert "unresolved" in p.fail("commit", "-m", "too soon")
    assert "conflict markers" in p.fail("add", "shared.txt")
    p.write("shared.txt", "l1\nBOTH\nl3\nl4\nl5\n")
    p.ok("add", "shared.txt")
    p.ok("commit")  # message defaults to the merge message
    assert "Merge:" in p.ok("log")
    assert p.read("shared.txt") == "l1\nBOTH\nl3\nl4\nl5\n"
    assert "Unmerged" not in p.ok("status")


def test_merge_abort_restores_head(p):
    two_branches(p)
    p.commit("shared.txt", "l1\nFEATURE\nl3\nl4\nl5\n")
    p.ok("checkout", "main")
    p.commit("shared.txt", "l1\nMAIN\nl3\nl4\nl5\n")
    p.fail("merge", "feature")
    p.ok("merge", "--abort")
    assert p.read("shared.txt") == "l1\nMAIN\nl3\nl4\nl5\n"
    assert "working tree clean" in p.ok("status")
    assert "no merge" in p.fail("merge", "--abort")


def test_delete_modify_conflict(p):
    two_branches(p)
    p.write("shared.txt", "l1\nl2\nCHANGED\nl4\nl5\n")
    p.ok("add", "shared.txt")
    p.ok("commit", "-m", "modify")
    p.ok("checkout", "main")
    (p.root / "shared.txt").unlink()
    p.ok("add", "shared.txt")
    p.ok("commit", "-m", "delete")
    code, out, _ = p.mg("merge", "feature")
    assert code == 1 and "CONFLICT" in out
    # resolve by keeping deletion
    (p.root / "shared.txt").unlink()
    p.ok("add", "shared.txt")
    p.ok("commit", "-m", "resolved")
    assert not (p.root / "shared.txt").exists()


def test_add_add_conflict(p):
    p.commit("base.txt", "b\n")
    p.ok("checkout", "-b", "feature")
    p.commit("new.txt", "feature version\n")
    p.ok("checkout", "main")
    p.commit("new.txt", "main version\n")
    code, out, _ = p.mg("merge", "feature")
    assert code == 1 and "both added" in out


def test_binary_conflict_keeps_ours(p):
    p.commit("b.bin", b"\x00base")
    p.ok("checkout", "-b", "feature")
    p.commit("b.bin", b"\x00feature")
    p.ok("checkout", "main")
    p.commit("b.bin", b"\x00main")
    code, out, _ = p.mg("merge", "feature")
    assert code == 1 and "binary" in out
    assert (p.root / "b.bin").read_bytes() == b"\x00main"


def test_merge_refused_with_dirty_tree_or_state(p):
    two_branches(p)
    p.commit("f.txt", "f\n")
    p.ok("checkout", "main")
    p.commit("m.txt", "m\n")
    p.write("f.txt", "untracked collision\n")
    assert "untracked" in p.fail("merge", "feature")
    assert p.read("f.txt") == "untracked collision\n"
    (p.root / "f.txt").unlink()
    p.write("m.txt", "dirty\n")
    p.write("other.txt", "x\n")
    p.ok("add", "other.txt")
    assert "staged" in p.fail("merge", "feature")


def test_merge_unknown_branch(p):
    p.commit("a.txt", "1\n")
    assert "unknown" in p.fail("merge", "ghost")
