import os

import pytest

from minigit.repository import Repository
from minigit.utils.atomic_write import atomic_write


def test_clean_repo_ok(p):
    p.commit("a.txt", "1\n")
    p.ok("branch", "b")
    assert "Repository OK" in p.ok("fsck")


def test_detects_corrupted_blob(p):
    p.commit("a.txt", "precious\n")
    repo = Repository.find(p.root)
    blob = repo.snapshot_of(repo.refs.head_commit())["a.txt"].object_id
    path = repo.store.path_for(blob)
    path.write_bytes(b"blob 8\0tampered")
    out = p.fail("fsck")
    assert "corrupt" in out and blob[:10] in out


def test_detects_missing_object(p):
    p.commit("a.txt", "x\n")
    repo = Repository.find(p.root)
    blob = repo.snapshot_of(repo.refs.head_commit())["a.txt"].object_id
    repo.store.path_for(blob).unlink()
    assert "not found" in p.fail("fsck")


def test_detects_invalid_and_dangling_refs(p):
    p.commit("a.txt", "x\n")
    heads = p.root / ".minigit" / "refs" / "heads"
    (heads / "garbage").write_text("not-a-hash\n")
    (heads / "dangling").write_text("a" * 64 + "\n")
    out = p.fail("fsck")
    assert "garbage" in out and "dangling" in out


def test_unreachable_objects_reported_not_deleted(p):
    p.commit("a.txt", "x\n")
    repo = Repository.find(p.root)
    orphan = repo.store.write_object("blob", b"orphan")
    out = p.ok("fsck")
    assert "unreachable blob" in out and orphan in out
    assert repo.store.object_exists(orphan)


def test_failed_write_leaves_no_partial_file(tmp_path, monkeypatch):
    target = tmp_path / "f.txt"
    atomic_write(target, b"old")

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        atomic_write(target, b"new", tmp_dir=tmp_path / "tmp")
    assert target.read_bytes() == b"old"
    assert list((tmp_path / "tmp").iterdir()) == []


def test_stale_tmp_files_cleaned_on_startup(p):
    stale = p.root / ".minigit" / "tmp" / "tmp_abandoned"
    stale.write_bytes(b"half")
    p.ok("status")
    assert not stale.exists()


def test_empty_binary_large_files_roundtrip(p):
    p.write("empty.txt", "")
    p.write("bin.dat", bytes(range(256)) * 10)
    p.write("big.bin", os.urandom(3 * 1024 * 1024))
    p.ok("add", ".")
    p.ok("commit", "-m", "odd files")
    for name in ("empty.txt", "bin.dat", "big.bin"):
        (p.root / name).unlink()
    p.ok("restore", ".")
    assert (p.root / "empty.txt").read_bytes() == b""
    assert len((p.root / "big.bin").read_bytes()) == 3 * 1024 * 1024
    assert "working tree clean" in p.ok("status")
    assert "OK" in p.ok("fsck")
