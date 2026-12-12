"""Only reviewed, bundled knowledge is addressable. Never load paths supplied by callers."""

import hashlib
import json
from importlib.resources import files


def digest(value):
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    return hashlib.sha256(encoded.encode()).hexdigest()


def card(unit="S07", expected_revision=None):
    if unit != "S07":
        raise ValueError("unknown_unit")
    value = json.loads(
        files("akg").joinpath("assets/s07.json").read_text(encoding="utf-8")
    )
    if (value["schema"], value["unit"], value["mode"]) != (
        "akg.knowledge/1",
        unit,
        "knowledge_only",
    ):
        raise ValueError("unsupported_card")
    revision = digest(value)
    if expected_revision is not None and expected_revision != revision:
        raise ValueError("knowledge_changed")
    return {"knowledge": value, "revision": revision, "executable": False}
