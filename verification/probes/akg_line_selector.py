"""Pure selector for isolated evaluation. Inputs must already use integer kV."""

import re

__all__ = ["select_line_ids_by_voltage"]

MAX_ROWS = 256
MAX_ID_LENGTH = 128
ID_PATTERN = r"^[^,;\x00-\x1f\x7f]+$"
MIN_KV = -(2**31)
MAX_KV = 2**31 - 1


def _integer(value):
    return type(value) is int and MIN_KV <= value <= MAX_KV


def select_line_ids_by_voltage(lines: list[dict], voltage_kv: int) -> list[str]:
    """Project matching IDs in input order, preserving duplicates.

    Every row must contain exactly line_id and voltage_kv. Validate all rows,
    including non-matches. A voltage class code must be resolved by the caller.
    Return a new list or raise ValueError on invalid input.
    """
    if not _integer(voltage_kv) or not isinstance(lines, list) or len(lines) > MAX_ROWS:
        raise ValueError("invalid voltage or list size")
    result = []
    for row in lines:
        if not isinstance(row, dict) or set(row) != {"line_id", "voltage_kv"}:
            raise ValueError("expected line_id and voltage_kv")
        id_ = row["line_id"]
        if not (
            _integer(row["voltage_kv"])
            and isinstance(id_, str)
            and id_.strip()
            and len(id_) <= MAX_ID_LENGTH
            and re.fullmatch(ID_PATTERN, id_)
            and all(not 0xD800 <= ord(ch) <= 0xDFFF for ch in id_)
        ):
            raise ValueError("invalid line identifier or voltage")
        if row["voltage_kv"] == voltage_kv:
            result.append(id_)
    return result
