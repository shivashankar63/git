def test_unstaged_and_staged_diff(p):
    p.commit("a.txt", "one\ntwo\nthree\n")
    p.write("a.txt", "one\nTWO\nthree\n")
    out = p.ok("diff")
    assert "-two" in out and "+TWO" in out and "a/a.txt" in out
    assert p.ok("diff", "--staged") == ""
    p.ok("add", "a.txt")
    assert p.ok("diff") == ""
    assert "+TWO" in p.ok("diff", "--staged")


def test_commit_to_commit_diff(p):
    p.commit("a.txt", "v1\n")
    first = p.head()
    p.commit("a.txt", "v2\n")
    p.commit("new.txt", "n\n")
    out = p.ok("diff", first, p.head())
    assert "-v1" in out and "+v2" in out
    assert "new file mode" in out


def test_deleted_file_diff(p):
    p.commit("a.txt", "bye\n")
    (p.root / "a.txt").unlink()
    out = p.ok("diff")
    assert "deleted file mode" in out and "-bye" in out


def test_binary_detected(p):
    p.commit("img.bin", b"\x00\x01\x02binary")
    p.write("img.bin", b"\x00\x01\x03other")
    assert "Binary files" in p.ok("diff")


def test_missing_trailing_newline_is_a_change(p):
    p.commit("a.txt", "x\n")
    p.write("a.txt", "x")
    assert "No newline" in p.ok("diff")


def test_diff_argument_errors(p):
    p.commit("a.txt", "1\n")
    assert "exactly two" in p.fail("diff", "HEAD")
