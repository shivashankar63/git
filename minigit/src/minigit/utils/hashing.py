import hashlib
import re

_OID_RE = re.compile(r"[0-9a-f]{64}")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_valid_object_id(value: object) -> bool:
    return isinstance(value, str) and _OID_RE.fullmatch(value) is not None
