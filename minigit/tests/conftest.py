import os
from pathlib import Path

import pytest

from minigit.cli import main


class Project:
    def __init__(self, root: Path, capsys):
        self.root = root
        self.capsys = capsys

    def mg(self, *args):
        """Run a minigit command; return (exit_code, stdout, stderr)."""
        self.capsys.readouterr()
        code = main(list(args))
        out, err = self.capsys.readouterr()
        return code, out, err

    def ok(self, *args) -> str:
        code, out, err = self.mg(*args)
        assert code == 0, f"minigit {' '.join(args)} failed: {out}{err}"
        return out

    def fail(self, *args) -> str:
        code, out, err = self.mg(*args)
        assert code != 0, f"minigit {' '.join(args)} unexpectedly succeeded: {out}"
        return out + err

    def write(self, rel, content="x\n"):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_bytes(content.encode("utf-8"))
        return p

    def read(self, rel) -> str:
        return (self.root / rel).read_text(encoding="utf-8")

    def commit(self, rel, content, message=None):
        self.write(rel, content)
        self.ok("add", rel)
        self.ok("commit", "-m", message or f"edit {rel}")

    def head(self) -> str:
        return self.ok("log", "--oneline", "-n", "1").split()[0]

    def objects(self) -> int:
        return sum(1 for _ in (self.root / ".minigit" / "objects").rglob("*") if _.is_file())


@pytest.fixture
def p(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MINIGIT_AUTHOR", "Tester")
    project = Project(tmp_path, capsys)
    project.ok("init")
    return project


@pytest.fixture
def bare(tmp_path, monkeypatch, capsys):
    """A project directory without init."""
    monkeypatch.chdir(tmp_path)
    return Project(tmp_path, capsys)
