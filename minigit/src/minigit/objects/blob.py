"""A blob is raw file content. Helpers keep the encoding in one place (store.py)."""

from ..errors import CorruptObjectError


def read_blob(store, object_id: str) -> bytes:
    kind, data = store.read_object(object_id)
    if kind != "blob":
        raise CorruptObjectError(f"object {object_id} is a {kind}, expected a blob")
    return data
