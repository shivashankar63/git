def test_init_creates_layout(p):
    g = p.root / ".minigit"
    for sub in ("objects", "refs/heads", "refs/tags", "logs", "tmp"):
        assert (g / sub).is_dir()
    assert (g / "HEAD").read_text().strip() == "ref: refs/heads/main"
    assert (g / "config.json").is_file() and (g / "index.json").is_file()
    assert not (g / "refs/heads/main").exists()  # unborn


def test_init_twice_fails(p):
    assert "already exists" in p.fail("init")


def test_command_outside_repo_fails(bare):
    assert "not a MiniGit repository" in bare.fail("status")


def test_works_from_subdirectory(p, monkeypatch):
    p.write("sub/a.txt", "a\n")
    monkeypatch.chdir(p.root / "sub")
    p.ok("add", "a.txt")
    p.ok("commit", "-m", "from sub")
    assert "from sub" in p.ok("log")
