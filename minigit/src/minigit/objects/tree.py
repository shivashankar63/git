"""Tree objects: a directory listing, serialized deterministically."""

import json
from dataclasses import dataclass

from ..errors import CorruptObjectError, MiniGitError
from ..utils.hashing import is_valid_object_id
from ..utils.paths import GITDIR_NAME
from .base import DIR_MODE, VALID_FILE_MODES, Entry


@dataclass(frozen=True)
class TreeEntry:
    name: str
    type: str  # "blob" or "tree"
    mode: str
    object_id: str


def serialize_tree(entries: list[TreeEntry]) -> bytes:
    ordered = sorted(entries, key=lambda e: e.name)
    payload = [
        {"name": e.name, "type": e.type, "mode": e.mode, "object_id": e.object_id}
        for e in ordered
    ]
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _valid_name(name: object) -> bool:
    return (isinstance(name, str) and name not in ("", ".", "..", GITDIR_NAME)
            and "/" not in name and "\\" not in name and "\0" not in name)


def parse_tree(data: bytes) -> list[TreeEntry]:
    try:
        raw = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise CorruptObjectError("tree object is not valid JSON")
    if not isinstance(raw, list):
        raise CorruptObjectError("tree object has the wrong shape")
    entries = []
    seen = set()
    for item in raw:
        if not isinstance(item, dict):
            raise CorruptObjectError("tree entry has the wrong shape")
        name, kind = item.get("name"), item.get("type")
        mode, oid = item.get("mode"), item.get("object_id")
        if not _valid_name(name) or name in seen:
            raise CorruptObjectError(f"tree entry has an invalid or duplicate name: {name!r}")
        if kind not in ("blob", "tree") or not is_valid_object_id(oid):
            raise CorruptObjectError(f"tree entry {name!r} is malformed")
        if (kind == "blob" and mode not in VALID_FILE_MODES) or (kind == "tree" and mode != DIR_MODE):
            raise CorruptObjectError(f"tree entry {name!r} has an invalid mode")
        seen.add(name)
        entries.append(TreeEntry(name, kind, mode, oid))
    return entries


def build_tree(store, snapshot: dict[str, Entry]) -> str:
    """Write tree objects (bottom-up) for a flat {path: Entry} snapshot; return the root ID."""
    root: dict = {}
    for path, entry in snapshot.items():
        parts = path.split("/")
        node = root
        for part in parts[:-1]:
            child = node.setdefault(part, {})
            if not isinstance(child, dict):
                raise MiniGitError(f"'{path}': a parent is tracked as a file")
            node = child
        if parts[-1] in node:
            raise MiniGitError(f"'{path}' is tracked as both a file and a directory")
        node[parts[-1]] = entry

    def write(node: dict) -> str:
        entries = []
        for name, value in node.items():
            if isinstance(value, dict):
                entries.append(TreeEntry(name, "tree", DIR_MODE, write(value)))
            else:
                entries.append(TreeEntry(name, "blob", value.mode, value.object_id))
        return store.write_object("tree", serialize_tree(entries))

    return write(root)


def read_tree(store, tree_id: str) -> list[TreeEntry]:
    kind, data = store.read_object(tree_id)
    if kind != "tree":
        raise CorruptObjectError(f"object {tree_id} is a {kind}, expected a tree")
    return parse_tree(data)


def flatten_tree(store, tree_id: str, prefix: str = "") -> dict[str, Entry]:
    """Read a tree back into a flat {path: Entry} snapshot."""
    result: dict[str, Entry] = {}
    for entry in read_tree(store, tree_id):
        path = prefix + entry.name
        if entry.type == "tree":
            result.update(flatten_tree(store, entry.object_id, path + "/"))
        else:
            result[path] = Entry(entry.object_id, entry.mode)
    return result
