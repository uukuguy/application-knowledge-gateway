"""Render query paths from a verified report, with optional same-audit labels."""

from collections import defaultdict


def reads_for(unit, inputs, hints):
    """Keep the report as the source of all operators, positions and identifiers."""
    by_path = defaultdict(list)
    for item in inputs.get("reads", []):
        by_path[tuple(item["path"])].append(item)
    rows = []
    for path in unit.get("query_paths", []):
        row = dict(path)
        rows.append(row)
        if "gap" in path:
            continue
        matches = by_path[tuple(path["path"])]
        if len(matches) != 1 or matches[0]["site"] != path["site"]:
            row["label_gap"] = "no_bound_catalog"
            continue
        view = matches[0]
        if "gap" in view:
            row["label_gap"] = view["gap"]
            continue
        sources = [
            h for h in hints if h["term"] == view["term"] and path["site"] in h["sites"]
        ]
        fields = view["fields"] + [p["field"] for p in view["predicates"]]
        if (
            len(sources) != 1
            or not set(fields) <= set(sources[0]["fields"])
            or len(view["fields"]) != len(path["columns"])
            or len(view["predicates"]) != len(path["predicates"])
            or any(
                any(p[k] != q[k] for k in ("op", "bind", "parameter"))
                for p, q in zip(path["predicates"], view["predicates"], strict=True)
            )
        ):
            row["label_gap"] = "mismatched_catalog"
            continue
        row.update(
            term=view["term"],
            label=sources[0]["label"],
            fields=view["fields"],
            predicates=[
                dict(p, field=q["field"])
                for p, q in zip(path["predicates"], view["predicates"], strict=True)
            ],
        )
    return rows


def query_view(report, unit, inputs, hints):
    rows = reads_for(unit, inputs, hints)
    for row in rows:
        site = report["calls"][row["site"]]
        row.update(method=site["caller"], offset=site["offset"])
    return dict(
        policy=report["query"]["policy"],
        reads=rows,
        gaps=unit["query_gaps"],
    )
