"""Read only same-report, same-audit catalog evidence from local draft imports."""

import json
import re
from akg.knowledge import digest
from .metric_checks import checks, scoped_metrics, scoped_attributes
from .queries import reads_for
from . import catalog_review, observations, position_review


def imported_catalogs(db):
    tables = {
        row[0]
        for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if not {"discovery_imports", "discovery_evidence"} <= tables:
        return {}
    boundaries = {}
    if "discovery_boundaries" in tables:
        for key, initial, stamp, raw in db.execute(
            """SELECT b.draft,b.initial,b.audit,b.evidence FROM discovery_boundaries b
               JOIN drafts d ON d.id=b.draft AND d.revision=b.initial
               JOIN discovery_imports i ON i.draft=b.draft AND i.initial=b.initial"""
        ):
            evidence = json.loads(raw)
            if digest([key, initial, evidence]) == stamp:
                boundaries[key] = evidence
    snapshots = checks(db)
    comparisons = catalog_review.bindings(db)
    experiments = observations.latest(db)
    reports = {}
    scans = {}
    for ref, raw in db.execute("SELECT revision, report FROM discovery_evidence"):
        report = json.loads(raw)
        if digest(report) == ref:
            reports[ref] = {u["entry"]: u for u in report["units"]}
            if "returns" in report:
                scans[ref] = dict(
                    scan_report=report,
                    entry_ids={u["entry"]: i for i, u in enumerate(report["units"])},
                )
    result = {}
    for key, ref, raw in db.execute(
        "SELECT draft, revision, note FROM discovery_imports"
    ):
        note = json.loads(raw) or {}
        if ref in reports and note.get("inference"):
            inference = note["inference"]
            result[key] = (
                ref,
                reports[ref],
                dict(
                    inference,
                    **scans.get(ref, {}),
                    boundary_review=boundaries.get(key),
                    catalog_binding=comparisons.get(key),
                    experiments=experiments.get(key, []),
                    metric_check=snapshots.get((ref, inference.get("catalog"))),
                ),
            )
    return result


def catalog_links(key, knowledge, imported):
    if not imported:
        return
    ref, units, inference = imported
    evidence = knowledge["evidence"]
    catalog = inference.get("catalog")
    if not catalog or not re.fullmatch("[a-f0-9]{64}", catalog):
        return
    if not any(
        e["project"] == "AKG-LLM" and e["ref"] == inference["audit"] for e in evidence
    ):
        return
    entry = next(
        (
            e["item"]
            for e in evidence
            if e["ref"] == ref
            and e["item"] in units
            and digest([e["project"], e["item"], ref])[:32] == key
            and knowledge["unit"] == e["project"] + "-" + digest(e["item"])[:16]
        ),
        None,
    )
    if not entry or not position_review.bound(inference, evidence, entry):
        return
    unit = units[entry]
    if not unit or unit.get("entry", entry) != entry:
        return
    staged = "source_hints" in inference
    if staged and not any(
        e["project"] == "AKG-Catalog" and e["ref"] == catalog for e in evidence
    ):
        return
    metrics = scoped_metrics(unit, inference)
    attributes = scoped_attributes(unit, inference)
    reads = reads_for(
        unit, inference.get("query_inputs", {}), inference.get("source_hints", [])
    )
    cited = {h["term"] for h in inference.get("hints", [])}
    for hint in inference.get("source_hints", inference.get("hints", [])):
        sites = hint["sites"]
        if (
            not sites
            or not set(sites) <= set(unit["site_ids"])
            or (staged and hint.get("catalog") != catalog)
        ):
            continue
        scoped = [row for row in reads if row.get("term") == hint["term"]]
        fields = hint.get("fields", [])
        if scoped:
            used = {
                label
                for row in scoped
                for label in row["fields"] + [p["field"] for p in row["predicates"]]
            }
            fields = [field for field in fields if field in used]
        bound = [
            a
            for a in attributes
            if a["term"] == hint["term"] and set(a["path"]).intersection(sites)
        ]
        measures = [
            m
            for m in metrics
            if m["term"] == hint["term"] and set(sites).intersection(m["path"])
        ]
        if bound or any(m["operand"] == "pipeline" for m in measures):
            used = {a["field"] for a in [*bound, *measures]}
            fields = [f for f in fields if f in used]
        yield dict(
            term=hint["term"],
            label=hint["label"],
            catalog=catalog,
            fields=fields,
            catalog_fields=hint.get("fields", []),
            attributes=bound,
            metrics=measures,
            sites=sites,
            report=ref,
            basis=("cited" if hint["term"] in cited else "matched")
            if staged
            else "posthoc",
        )


def comparison_for(key, knowledge, imported):
    if imported:
        ref, _, inference = imported
        attached = inference.get("catalog_binding")
        if attached and attached[0] == catalog_review.scope(key, ref, inference):
            return catalog_review.compare(attached[1], catalog_links(key, knowledge, imported))
