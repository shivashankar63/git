"""Commit objects: a snapshot (tree) plus history metadata."""

import json
from dataclasses import dataclass, field

from ..errors import CorruptObjectError
from ..utils.hashing import is_valid_object_id


@dataclass
class Commit:
    tree: str
    parents: list[str] = field(default_factory=list)
    author: str = "Developer"
    timestamp: str = ""
    message: str = ""

    def serialize(self) -> bytes:
        payload = {
            "tree": self.tree,
            "parents": list(self.parents),
            "author": self.author,
            "timestamp": self.timestamp,
            "message": self.message,
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    @classmethod
    def parse(cls, data: bytes) -> "Commit":
        try:
            raw = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise CorruptObjectError("commit object is not valid JSON")
        if not isinstance(raw, dict):
            raise CorruptObjectError("commit object has the wrong shape")
        tree, parents = raw.get("tree"), raw.get("parents")
        if not is_valid_object_id(tree):
            raise CorruptObjectError("commit has an invalid tree ID")
        if not isinstance(parents, list) or not all(is_valid_object_id(p) for p in parents):
            raise CorruptObjectError("commit has invalid parent IDs")
        for key in ("author", "timestamp", "message"):
            if not isinstance(raw.get(key), str):
                raise CorruptObjectError(f"commit is missing '{key}'")
        return cls(tree, parents, raw["author"], raw["timestamp"], raw["message"])
