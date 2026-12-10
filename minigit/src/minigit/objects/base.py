from typing import NamedTuple

OBJECT_KINDS = ("blob", "tree", "commit")
FILE_MODE = "100644"
EXEC_MODE = "100755"
DIR_MODE = "040000"
VALID_FILE_MODES = (FILE_MODE, EXEC_MODE)


class Entry(NamedTuple):
    """A file in a snapshot: which blob it is, and its mode."""

    object_id: str
    mode: str
