"""Crash-safe file writes: write a temp file, fsync, then atomically rename into place."""

import os
import tempfile
from pathlib import Path


def _umask() -> int:
    current = os.umask(0)
    os.umask(current)
    return current


def atomic_write(path, data: bytes, tmp_dir=None, executable: bool = False) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_parent = Path(tmp_dir) if tmp_dir is not None else path.parent
    tmp_parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=tmp_parent, prefix="tmp_")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if os.name != "nt":
            base = 0o777 if executable else 0o666
            os.chmod(tmp_name, base & ~_umask())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def cleanup_tmp(tmp_dir) -> None:
    """Remove temp files left behind by an interrupted write."""
    tmp_dir = Path(tmp_dir)
    if not tmp_dir.is_dir():
        return
    for item in tmp_dir.iterdir():
        try:
            if item.is_file() or item.is_symlink():
                item.unlink()
        except OSError:
            pass
