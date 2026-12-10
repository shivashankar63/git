import pytest

from minigit.errors import (CorruptObjectError, InvalidObjectIdError,
                            ObjectNotFoundError)
from minigit.objects.base import Entry
from minigit.objects.store import ObjectStore
from minigit.objects.tree import build_tree, flatten_tree


@pytest.fixture
def store(tmp_path):
    return ObjectStore(tmp_path / "objects", tmp_path / "tmp")


def test_roundtrip_and_dedup(store):
    a = store.write_object("blob", b"hello")
    assert store.write_object("blob", b"hello") == a
    assert store.read_object(a) == ("blob", b"hello")
    assert store.object_exists(a) and store.verify_object(a)
    assert len(list(store.iter_object_ids())) == 1


def test_id_is_hash_of_encoding(store):
    import hashlib
    assert store.write_object("blob", b"x") == hashlib.sha256(b"blob 1\0x").hexdigest()


def test_bad_ids_and_missing(store):
    with pytest.raises(InvalidObjectIdError):
        store.read_object("../../etc/passwd")
    with pytest.raises(ObjectNotFoundError):
        store.read_object("a" * 64)
    assert store.verify_object("a" * 64) is False


def test_corruption_detected(store):
    oid = store.write_object("blob", b"hello")
    path = store.path_for(oid)
    path.write_bytes(path.read_bytes() + b"!")
    with pytest.raises(CorruptObjectError):
        store.read_object(oid)
    assert store.verify_object(oid) is False
    assert store.write_object("blob", b"hello") == oid  # rewriting heals it
    assert store.verify_object(oid)


def test_tree_is_deterministic_and_roundtrips(store):
    e = Entry(store.write_object("blob", b"1"), "100644")
    f = Entry(store.write_object("blob", b"2"), "100755")
    snap1 = {"b/z.txt": e, "a.txt": f, "b/y/q.txt": e}
    snap2 = dict(reversed(list(snap1.items())))
    t1 = build_tree(store, snap1)
    assert t1 == build_tree(store, snap2)
    assert flatten_tree(store, t1) == snap1
