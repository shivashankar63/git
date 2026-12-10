"""Content-addressable object store.

On disk an object is `<kind> <length>\\0<data>`, stored at objects/<id[:2]>/<id[2:]>,
where id = SHA-256 of that complete encoding.
"""

import re
from pathlib import Path

from ..errors import (CorruptObjectError, InvalidObjectIdError, MiniGitError,
                      ObjectNotFoundError)
from ..utils.atomic_write import atomic_write
from ..utils.hashing import is_valid_object_id, sha256_hex
from .base import OBJECT_KINDS

_LENGTH_RE = re.compile(r"[0-9]+")


class ObjectStore:
    def __init__(self, objects_dir, tmp_dir):
        self.objects_dir = Path(objects_dir)
        self.tmp_dir = Path(tmp_dir)

    # -- encoding -------------------------------------------------------
    @staticmethod
    def encode(kind: str, data: bytes) -> bytes:
        if kind not in OBJECT_KINDS:
            raise MiniGitError(f"unknown object type '{kind}'")
        return f"{kind} {len(data)}".encode("ascii") + b"\0" + data

    @staticmethod
    def decode(raw: bytes, object_id: str = "") -> tuple[str, bytes]:
        nul = raw.find(b"\0")
        label = f"object {object_id}" if object_id else "object"
        if nul < 0:
            raise CorruptObjectError(f"{label} is malformed (no header)")
        parts = raw[:nul].decode("ascii", "replace").split(" ")
        if len(parts) != 2 or parts[0] not in OBJECT_KINDS or not _LENGTH_RE.fullmatch(parts[1]):
            raise CorruptObjectError(f"{label} has a malformed header")
        data = raw[nul + 1:]
        if int(parts[1]) != len(data):
            raise CorruptObjectError(f"{label} has the wrong length")
        return parts[0], data

    def hash_object(self, kind: str, data: bytes) -> str:
        """Compute the ID an object would get, without storing it."""
        return sha256_hex(self.encode(kind, data))

    # -- paths ----------------------------------------------------------
    @staticmethod
    def _check_id(object_id: str) -> None:
        if not is_valid_object_id(object_id):
            raise InvalidObjectIdError(f"invalid object ID: {object_id!r}")

    def path_for(self, object_id: str) -> Path:
        self._check_id(object_id)
        return self.objects_dir / object_id[:2] / object_id[2:]

    # -- API ------------------------------------------------------------
    def write_object(self, object_type: str, data: bytes) -> str:
        encoded = self.encode(object_type, data)
        object_id = sha256_hex(encoded)
        path = self.path_for(object_id)
        try:
            if path.is_file() and path.read_bytes() == encoded:
                return object_id  # identical content already stored
        except OSError:
            pass
        atomic_write(path, encoded, tmp_dir=self.tmp_dir)  # also heals a corrupt copy
        return object_id

    def read_object(self, object_id: str) -> tuple[str, bytes]:
        path = self.path_for(object_id)
        if not path.is_file():
            raise ObjectNotFoundError(f"object not found: {object_id}")
        raw = path.read_bytes()
        if sha256_hex(raw) != object_id:
            raise CorruptObjectError(f"object {object_id} is corrupt (hash mismatch)")
        return self.decode(raw, object_id)

    def object_exists(self, object_id: str) -> bool:
        return self.path_for(object_id).is_file()

    def verify_object(self, object_id: str) -> bool:
        try:
            self.read_object(object_id)
        except MiniGitError:
            return False
        return True

    def iter_object_ids(self):
        """Yield the ID of every object file on disk (valid or not by name)."""
        if not self.objects_dir.is_dir():
            return
        for sub in sorted(self.objects_dir.iterdir()):
            if sub.is_dir() and len(sub.name) == 2:
                for item in sorted(sub.iterdir()):
                    if item.is_file():
                        yield sub.name + item.name
