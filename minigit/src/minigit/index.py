"""The staging area.

The index is the complete snapshot the *next commit* will contain: {path: Entry}.
A staged deletion is simply a path that is in HEAD but absent from the index.
The API below is independent of the JSON serialization.
"""

import json
from pathlib import Path

from .errors import MiniGitError
from .objects.base import VALID_FILE_MODES, Entry
from .utils.atomic_write import atomic_write
from .utils.hashing import is_valid_object_id
from .utils.paths import find_file_dir_conflicts, normalize_repo_path


class Index:
    VERSION = 1

    def __init__(self, path, tmp_dir, entries: dict[str, Entry] | None = None):
        self.path = Path(path)
        self.tmp_dir = Path(tmp_dir)
        self._entries: dict[str, Entry] = dict(entries or {})

    # -- persistence ----------------------------------------------------
    @classmethod
    def load(cls, path, tmp_dir) -> "Index":
        path = Path(path)
        if not path.is_file():
            return cls(path, tmp_dir)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            entries = {}
            for item in raw["entries"]:
                p = normalize_repo_path(item["path"])
                oid, mode = item["object_id"], item["mode"]
                if not is_valid_object_id(oid) or mode not in VALID_FILE_MODES:
                    raise ValueError(p)
                entries[p] = Entry(oid, mode)
        except (ValueError, KeyError, TypeError, OSError, MiniGitError) as exc:
            raise MiniGitError(f"index is corrupt ({exc}); cannot continue") from exc
        return cls(path, tmp_dir, entries)

    def save(self) -> None:
        conflicts = find_file_dir_conflicts(self._entries)
        if conflicts:
            raise MiniGitError(f"'{conflicts[0]}' would be tracked as both a file and a directory")
        payload = {
            "version": self.VERSION,
            "entries": [
                {"path": p, "object_id": e.object_id, "mode": e.mode, "stage": 0}
                for p, e in sorted(self._entries.items())
            ],
        }
        text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        atomic_write(self.path, text.encode("utf-8"), tmp_dir=self.tmp_dir)

    # -- access ---------------------------------------------------------
    def snapshot(self) -> dict[str, Entry]:
        return dict(self._entries)

    def paths(self) -> list[str]:
        return sorted(self._entries)

    def get(self, path: str) -> Entry | None:
        return self._entries.get(path)

    def __contains__(self, path: str) -> bool:
        return path in self._entries

    def set(self, path: str, entry: Entry) -> None:
        self._entries[normalize_repo_path(path)] = entry

    def remove(self, path: str) -> None:
        self._entries.pop(path, None)

    def replace(self, snapshot: dict[str, Entry]) -> None:
        self._entries = dict(snapshot)
