def test_commit_in_empty_repo_refused(p):
    assert "nothing to commit" in p.fail("commit", "-m", "x")


def test_allow_empty(p):
    p.ok("commit", "-m", "empty", "--allow-empty")
    assert "empty" in p.ok("log")


def test_empty_message_refused(p):
    p.write("a.txt")
    p.ok("add", "a.txt")
    assert "message" in p.fail("commit", "-m", "  ")


def test_history_and_show(p):
    p.commit("a.txt", "1\n", "first")
    p.commit("a.txt", "2\n", "second")
    p.commit("b.txt", "b\n", "third")
    out = p.ok("log")
    assert out.index("third") < out.index("second") < out.index("first")
    assert "Author: Tester" in out
    assert p.ok("log", "--oneline").count("\n") == 3
    shown = p.ok("show", "HEAD")
    assert "third" in shown and "A  b.txt" in shown
    assert "+b" in p.ok("show", "HEAD", "-p")


def test_show_by_prefix_and_unknown(p):
    p.commit("a.txt", "1\n", "first")
    short = p.head()
    assert "first" in p.ok("show", short)
    assert "unknown" in p.fail("show", "deadbeef")


def test_second_commit_has_parent_and_first_has_none(p):
    from minigit.repository import Repository
    p.commit("a.txt", "1\n")
    p.commit("a.txt", "2\n")
    repo = Repository.find(p.root)
    head = repo.refs.head_commit()
    c2 = repo.read_commit(head)
    assert len(c2.parents) == 1
    assert repo.read_commit(c2.parents[0]).parents == []


def test_unchanged_commit_refused(p):
    p.commit("a.txt", "1\n")
    assert "nothing to commit" in p.fail("commit", "-m", "again")


def test_log_reports_missing_parent(p):
    from minigit.repository import Repository
    p.commit("a.txt", "1\n", "first")
    p.commit("a.txt", "2\n", "second")
    repo = Repository.find(p.root)
    parent = repo.read_commit(repo.refs.head_commit()).parents[0]
    repo.store.path_for(parent).unlink()
    code, out, err = p.mg("log")
    assert code != 0 and "second" in out and "damaged" in err


def test_empty_log(p):
    assert "No commits" in p.ok("log")
