"""Read-only, revision-scoped comparison of provisional synthetic column assignments."""

from collections import defaultdict

from akg.knowledge import digest


def revision(inference):
    return digest(
        [
            "akg.position-review/1",
            inference["audit"],
            inference["catalog"],
            inference["position_sha256"],
            inference["position_summary"],
            inference["source_hints"],
        ]
    )


def bound(inference, evidence, entry):
    """A copied or re-bound draft cannot retain the link after losing any citation."""
    if not {"position_sha256", "position_summary"}.intersection(inference):
        return not any(
            row.get("project") == "AKG-ColumnTrial" and row.get("item") == entry
            for row in evidence
        )
    try:
        refs = {(row["project"], row["ref"]) for row in evidence}
        return (
            ("AKG-LLM", inference["audit"]) in refs
            and ("AKG-Catalog", inference["catalog"]) in refs
            and any(
                row["project"] == "AKG-ColumnTrial"
                and row["ref"] == revision(inference)
                and row["item"] == entry
                for row in evidence
            )
        )
    except (TypeError, KeyError, AttributeError, ValueError):
        return False


def for_entry(panel, inference, knowledge, entry):
    summary = inference.get("position_summary")
    if not summary or not bound(inference, knowledge["evidence"], entry):
        return panel
    (hint,) = inference["source_hints"]
    shape = next(
        (
            s
            for s in panel["shapes"]
            if s["entry"] == entry
            and s["reader"] == summary["reader"]
            and s["path"] == summary["path"]
            and s["predicate"] == summary["predicate"] == "eq"
            and all(s[k] == summary[k]["position"] for k in ("condition", "projection"))
        ),
        None,
    )
    if not (
        shape
        and summary["field_identity_verified"] is False
        and hint["sites"] == shape["path"]
        and hint["term"] == summary["term"]
        and hint["catalog"] == inference["catalog"]
        and hint["fields"] == [summary[k]["field"] for k in ("condition", "projection")]
    ):
        return panel
    group = digest([panel["report"], shape, hint["catalog"], summary["observation"]])
    # Never write the annotation to the shared, per-report panel cache.
    return dict(
        panel,
        trial=dict(
            group=group,
            revision=inference["position_sha256"],
            label=hint["label"],
            term=hint["term"],
            condition=summary["condition"],
            projection=summary["projection"],
            batches=summary["batches"],
            checks=summary["checks"],
        ),
    )


def mark_conflicts(nodes):
    """Compare the same observed inputs and Java results, without merging any draft."""
    grouped = defaultdict(list)
    for node in nodes:
        if node.get("scope") == "draft":
            trial = node.get("derived", {}).get("reader_usage", {}).get("trial")
            if trial:
                grouped[trial["group"]].append(trial)
    for trials in grouped.values():
        assignments = {
            digest([r["term"], r["condition"], r["projection"]]) for r in trials
        }
        if len(assignments) > 1:
            for trial in trials:
                trial["conflicting_assignments"] = len(assignments)
