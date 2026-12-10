"""Comparing snapshots and rendering line diffs."""

import difflib
import re
from dataclasses import dataclass

from .objects.base import Entry

_LINE_RE = re.compile(r"[^\n]*\n|[^\n]+")


@dataclass(frozen=True)
class Change:
    path: str
    status: str  # "added" | "modified" | "deleted"
    old: Entry | None
    new: Entry | None


def diff_snapshots(old: dict[str, Entry], new: dict[str, Entry]) -> list[Change]:
    changes = []
    for path in sorted(set(old) | set(new)):
        a, b = old.get(path), new.get(path)
        if a == b:
            continue
        status = "added" if a is None else "deleted" if b is None else "modified"
        changes.append(Change(path, status, a, b))
    return changes


def is_binary(data: bytes) -> bool:
    if b"\0" in data[:8192]:
        return True
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return False


def split_lines(text: str) -> list[str]:
    """Split on '\\n' only (keeping the newline), so '\\r' is preserved as content."""
    return _LINE_RE.findall(text)


def _lines_for_diff(data: bytes) -> list[str]:
    lines = split_lines(data.decode("utf-8"))
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n\\ No newline at end of file\n"
    return lines


def unified_diff(path: str, old: bytes | None, new: bytes | None) -> str:
    a = _lines_for_diff(old) if old is not None else []
    b = _lines_for_diff(new) if new is not None else []
    fromfile = f"a/{path}" if old is not None else "/dev/null"
    tofile = f"b/{path}" if new is not None else "/dev/null"
    return "".join(difflib.unified_diff(a, b, fromfile, tofile))


def format_change(change: Change, old_data: bytes | None, new_data: bytes | None) -> str:
    """Render one file's change: header plus a unified diff (or a binary notice)."""
    out = [f"diff --minigit a/{change.path} b/{change.path}\n"]
    if change.status == "added":
        out.append(f"new file mode {change.new.mode}\n")
    elif change.status == "deleted":
        out.append(f"deleted file mode {change.old.mode}\n")
    elif change.old.mode != change.new.mode:
        out.append(f"old mode {change.old.mode}\nnew mode {change.new.mode}\n")
    if (old_data is not None and is_binary(old_data)) or (new_data is not None and is_binary(new_data)):
        out.append(f"Binary files a/{change.path} and b/{change.path} differ (no textual diff)\n")
        return "".join(out)
    body = unified_diff(change.path, old_data, new_data)
    if body:
        out.append(body)
        if not body.endswith("\n"):
            out.append("\n")
    return "".join(out)
