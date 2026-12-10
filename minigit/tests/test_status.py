def test_status_all_states(p):
    p.commit("keep.txt", "keep\n")
    p.commit("mod.txt", "m1\n")
    p.commit("gone.txt", "g\n")
    p.write("mod.txt", "m2\n")
    p.write("staged.txt", "s\n")
    p.ok("add", "staged.txt")
    (p.root / "gone.txt").unlink()
    p.write("untracked.txt", "u\n")
    out = p.ok("status")
    committed, _, rest = out.partition("Changes not staged for commit:")
    unstaged, _, untracked = rest.partition("Untracked files:")
    assert "new file:" in committed and "staged.txt" in committed
    assert "modified:" in unstaged and "mod.txt" in unstaged
    assert "deleted:" in unstaged and "gone.txt" in unstaged
    assert "untracked.txt" in untracked
    assert "keep.txt" not in out


def test_clean_tree(p):
    p.commit("a.txt", "a\n")
    assert "working tree clean" in p.ok("status")


def test_status_uses_content_not_timestamps(p):
    import os
    p.commit("a.txt", "same\n")
    path = p.write("a.txt", "same\n")
    os.utime(path, (1, 1))
    assert "working tree clean" in p.ok("status")
    p.write("a.txt", "diff!\n")  # same length, different content
    assert "modified:" in p.ok("status")
