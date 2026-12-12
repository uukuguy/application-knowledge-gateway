"""Test-only example. Does not represent or infer a deployed application's rules."""

from datetime import date


def classify(snapshot):
    scope = snapshot["scope"]
    if (scope["application"], scope["definition"], scope["access_revision"]) != (
        "fixture",
        "illustration-only",
        "test-only",
    ):
        raise ValueError("Fixture scope required")
    day = date.fromisoformat(scope["business_date"])

    def decide(row):
        if not all(
            row.get(k) for k in ("sender", "receiver", "valid_from", "valid_to")
        ):
            return "unresolved", "demo_incomplete"
        start, end = (date.fromisoformat(row[k]) for k in ("valid_from", "valid_to"))
        if start >= end or row.get("status") not in ("on", "off"):
            return "unresolved", "demo_ambiguous"
        if not start <= day < end:
            return "exclude", "demo_outside_window"
        if row["status"] == "off":
            return "exclude", "demo_inactive"
        if (row["sender"], row["receiver"]) == (scope["sender"], scope["receiver"]):
            return "include", "demo_forward"
        return "exclude", "demo_reverse"

    rows = []
    for row in snapshot["rows"]:
        decision, reason = decide(row)
        rows.append({**row, "decision": decision, "reason": reason})
    return {**snapshot, "rows": rows}
