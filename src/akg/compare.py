"""Offline reconciliation of two independently supplied, normalized S07 inventories."""

from collections import Counter
from datetime import date

from .knowledge import digest

SCOPE = (
    "application",
    "build",
    "definition",
    "config_revision",
    "business_date",
    "timezone",
    "sender",
    "receiver",
    "access_revision",
    "source_snapshot",
)
FIELDS = (
    "kind",
    "sender",
    "receiver",
    "status",
    "valid_from",
    "valid_to",
    "decision",
    "reason",
)
UNKNOWN = {"", "unknown", "pending", "unverified", "?", "待核", "未知"}


def known(value):
    return isinstance(value, str) and value.strip().casefold() not in UNKNOWN


def known_reference(value):
    """Placeholder text is not an evidence reference, even on both sides."""
    return known(value) and value.strip().casefold() not in {
        "n/a",
        "null",
        "none",
        "未提供",
        "未确认",
    }


def validate(snapshot):
    if not isinstance(snapshot, dict) or snapshot.get("schema") != "akg.s07.snapshot/1":
        raise ValueError("invalid_snapshot")
    scope = snapshot.get("scope")
    if not isinstance(scope, dict) or set(scope) != set(SCOPE):
        raise ValueError("invalid_scope")
    if not known_reference(snapshot.get("evidence_ref")) or not isinstance(
        snapshot.get("rows"), list
    ):
        raise ValueError("invalid_evidence")
    if type(snapshot.get("complete")) is not bool:
        raise ValueError("missing_coverage")
    if known(scope["business_date"]):
        day = date.fromisoformat(scope["business_date"])
        if day.isoformat() != scope["business_date"]:
            raise ValueError("invalid_business_date")
    for row in snapshot["rows"]:
        if (
            not isinstance(row, dict)
            or not known(row.get("id"))
            or set(row) - {"id", *FIELDS}
        ):
            raise ValueError("invalid_row")
        if any(v is not None and not isinstance(v, str) for v in row.values()):
            raise ValueError("invalid_field")
        if row.get("decision") not in {"include", "exclude", "unresolved"}:
            raise ValueError("invalid_decision")


def compare(reference, candidate):
    """A match describes the observed sample only. It can never authorize execution."""
    for sample in (reference, candidate):
        validate(sample)
    left, right = reference["scope"], candidate["scope"]
    blockers = [key for key in SCOPE if not known(left[key]) or left[key] != right[key]]
    if not (reference["complete"] and candidate["complete"]):
        blockers.append("coverage")
    if reference["evidence_ref"].strip() == candidate["evidence_ref"].strip():
        blockers.append("same_evidence")
    if not reference["rows"] and not candidate["rows"]:
        blockers.append("empty_sample")
    counts = [Counter(row["id"] for row in s["rows"]) for s in (reference, candidate)]
    duplicates = [{k: n for k, n in c.items() if n > 1} for c in counts]
    if any(duplicates):
        blockers.append("duplicate_identity")
    indexed = [
        {r["id"]: r for r in s["rows"] if c[r["id"]] == 1}
        for s, c in zip((reference, candidate), counts)
    ]
    differences, unresolved = [], []
    for key in sorted(counts[0].keys() | counts[1].keys()):
        if not counts[0][key] or not counts[1][key]:
            differences.append(
                {
                    "id": key,
                    "field": "membership",
                    "reference": counts[0][key],
                    "candidate": counts[1][key],
                }
            )
        if key not in indexed[0] or key not in indexed[1]:
            continue
        a, b = (index[key] for index in indexed)
        for field in FIELDS:
            x, y = a.get(field), b.get(field)
            if (
                not known(x)
                or not known(y)
                or (field == "decision" and "unresolved" in (x, y))
            ):
                unresolved.append({"id": key, "field": field})
            if x != y:
                differences.append(
                    {"id": key, "field": field, "reference": x, "candidate": y}
                )
    status = (
        "inconclusive"
        if blockers or unresolved
        else "different"
        if differences
        else "sample_match"
    )
    return {
        "schema": "akg.s07.comparison/1",
        "status": status,
        "executable": False,
        "inputs": [
            {"ref": s["evidence_ref"], "sha256": digest(s)}
            for s in (reference, candidate)
        ],
        "blockers": blockers,
        "duplicates": dict(zip(("reference", "candidate"), duplicates)),
        "differences": differences,
        "unresolved": unresolved,
    }
