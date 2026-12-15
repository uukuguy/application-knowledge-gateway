"""Read a bounded private evidence document without resolving any references."""

from hashlib import sha256
import json


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def read(path, expected=None, *, limit=64 << 20):
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit or (
        expected is not None and sha256(raw).hexdigest() != expected
    ):
        raise ValueError("size or checksum mismatch")
    return json.loads(raw, object_pairs_hook=unique)
