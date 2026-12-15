"""Read immutable synthetic checks without upgrading a draft or an old LLM audit."""

import json

from akg.knowledge import digest


def checks(db, report=None):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='metric_checks'"
    ).fetchone():
        return {}
    result = {}
    sql = "SELECT report,catalog,revision,payload FROM metric_checks"
    for ref, catalog, revision, payload in db.execute(
        sql + (" WHERE report=?" if report else ""), (report,) if report else ()
    ):
        item = json.loads(payload)
        if (
            digest(item) == revision
            and item["schema"] == "akg.synthetic-check/1"
            and item["report"] == ref
            and item["catalog"] == catalog
            and item["executable"] is False
        ):
            result[ref, catalog] = dict(item, revision=revision)
    return result


def scoped_pipeline(unit, inference):
    """Only bind a callback read to its unique consumer in this entry."""
    check = inference.get("metric_check")
    if not check or check["catalog"] != inference.get("catalog"):
        return
    groups = [g for g in check.get("pipelines", []) if g["method"] == unit["entry"]]
    if len(groups) != 1:
        return
    group = groups[0]
    reads = []
    for source in group["reads"]:
        if not (
            source["path"]
            and set(source["path"]) <= set(unit["site_ids"])
            and any(
                h["term"] == source["term"]
                and h["catalog"] == check["catalog"]
                and source["field"] in h["fields"]
                and set(h["sites"]).intersection(source["path"])
                for h in inference.get("source_hints", [])
            )
        ):
            return
        method = unit["entry"]
        if "callback" in source:
            matches = [
                h["method"]
                for h in unit.get("value_helpers", [])
                if h["offset"] == source["callback"]
            ]
            if len(matches) != 1 or matches[0] not in unit["logic_methods"]:
                return
            method = matches[0]
        reads.append(
            dict(
                source,
                method=method,
                revision=check["revision"],
                rows=check["rows"],
                dictionary=check["dictionary"],
            )
        )
    if reads:
        return dict(group, reads=reads, revision=check["revision"])


def scoped_metrics(unit, inference):
    check = inference.get("metric_check")
    if not check or check["catalog"] != inference.get("catalog"):
        return []
    results = [
        row
        for row in (scoped_pipeline(unit, inference) or {}).get("reads", [])
        if "quantity" in row
    ]
    groups = [(pair, [pair["x"], pair["y"]]) for pair in check["pairs"]]
    groups.extend((item, item["reads"]) for item in check.get("values", []))
    for pair, operands in groups:
        if pair["method"] not in unit.get("evidence_methods", []):
            continue
        if any(
            dep["site"] not in unit["site_ids"] for dep in pair.get("dependencies", [])
        ):
            continue
        if not all(
            set(s["path"]) <= set(unit["site_ids"])
            and any(
                h["term"] == s["term"]
                and h["catalog"] == check["catalog"]
                and s["field"] in h["fields"]
                and set(h["sites"]).intersection(s["path"])
                for h in inference.get("source_hints", [])
            )
            for s in operands
        ):
            continue
        for source in operands:
            results.append(
                dict(
                    source,
                    method=pair["method"],
                    offset=source.get("offset", pair["offset"]),
                    revision=check["revision"],
                    rows=check["rows"],
                    dictionary=check["dictionary"],
                )
            )
    return results


def scoped_attributes(unit, inference):
    """Do not treat identifier, endpoint or date columns as numeric metrics."""
    check = inference.get("metric_check")
    if not check or check["catalog"] != inference.get("catalog"):
        return []
    results = [
        row
        for row in (scoped_pipeline(unit, inference) or {}).get("reads", [])
        if "quantity" not in row
    ]
    for group in check.get("collections", []):
        if group["method"] != unit["entry"]:
            continue
        targets = [
            h["method"]
            for h in unit.get("value_helpers", [])
            if h["offset"] == group["selector"]
        ]
        if len(targets) != 1:
            continue
        if not all(
            set(row["path"]) <= set(unit["site_ids"])
            and any(
                h["term"] == row["term"]
                and h["catalog"] == check["catalog"]
                and row["field"] in h["fields"]
                and set(h["sites"]).intersection(row["path"])
                for h in inference.get("source_hints", [])
            )
            for row in group["reads"]
        ):
            continue
        for row in group["reads"]:
            selector = row["role"] in ("filter_key", "predicate")
            results.append(
                dict(
                    row,
                    method=targets[0] if selector else unit["entry"],
                    revision=check["revision"],
                )
            )
    return results


def verified_codes(report, inference):
    """Match the ordered fixture dictionary to the actual scan. Never decode by position alone."""
    import re

    check = inference.get("metric_check") or {}
    values = check.get("state_codes")
    if not (
        check.get("catalog") == inference.get("catalog")
        and isinstance(values, list)
        and 0 < len(values) <= 128
        and all(
            isinstance(v, str) and re.fullmatch("[a-zA-Z0-9_.-]{1,32}", v)
            for v in values
        )
        and len(set(values)) == len(values)
        and report.get("states", {}).get("book")
        == dict(revision=digest(values), size=len(values))
    ):
        return ()
    return values
