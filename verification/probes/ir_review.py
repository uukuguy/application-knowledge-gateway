"""Conservative discovery triage for the fixed synthetic trial, without names or labels."""

from analyzer import grounding, metrics, semantic
from akg.knowledge import digest


def review(report, catalog, inputs, snapshot):
    """Propose a floor for review. Neither execution count nor a model title is a rule."""
    if snapshot["scope"] != digest(
        [report, catalog, inputs, [u["logic"] for u in snapshot["units"]]]
    ):
        raise ValueError("wrong baseline")
    data = semantic.contextual_data(report, "", True)
    if inputs:
        metrics.attach(report, catalog, inputs, data)
    grounding.prepare(report, data, catalog, inputs)
    result = []
    for unit, row, candidate in zip(
        report["units"], snapshot["units"], data["candidates"], strict=True
    ):
        ir = row["logic"]
        facts = candidate["entry_evidence"]
        clauses = ir["clauses"]
        returned = [c["id"] for c in clauses if c["kind"] == "return"]
        dependencies = [c["id"] for c in clauses if c["kind"] == "dependency"]
        accesses = [c["id"] for c in clauses if c["kind"] == "access"]
        conditions = [
            c["id"] for c in clauses if c["kind"] in ("branch", "repair", "predicate")
        ]
        pipeline = any(
            x.get("reads") and not x.get("gap")
            for x in candidate.get("synthetic_pipelines", [])
        )
        roles = bool(
            facts["checked_fields"]
            or pipeline
            or candidate.get("synthetic_collections")
        )
        operation = bool(returned and facts["formulas"] and not facts["return_gap"])
        reasons = []
        if not operation:
            reasons.append("unresolved_return")
        if not accesses and not dependencies:
            reasons.append("unknown_source")
        if not roles:
            reasons.append("unbound_local_fields")
        if unit["possible_implementations"]:
            reasons.append("unresolved_dispatch")
        if facts.get("missing_links"):
            reasons.append("unlinked_arguments")
        if candidate.get("result_scope", {}).get("operation") == "aggregate_gap":
            reasons.append("aggregate_owner_unknown")
        # A missing dictionary leaves the business interpretation open.
        # Independently report whether a reviewer can follow the calculation.
        structural_gaps = {"unresolved_return", "unknown_source", "unresolved_dispatch"}
        structure = (
            "未评估"
            if not clauses
            else ("低" if structural_gaps.intersection(reasons) else "较高")
        )
        field_basis = (
            "合成列依据"
            if roles
            else ("目录线索" if facts["catalog_terms"] else "缺失")
        )
        if dependencies and not accesses:
            field_basis = "下层结果"
            if not roles:
                reasons.remove("unbound_local_fields")
        grade = structure
        if structure == "较高" and (not roles or "unlinked_arguments" in reasons):
            grade = "未评估"
        result.append(
            dict(
                entry=digest(ir["entry"]),
                floor=grade,
                structure=structure,
                field_basis=field_basis,
                terms=facts["catalog_terms"],
                reasons=reasons,
                source=accesses,
                fields=facts["checked_fields"],
                attribute_pipeline=pipeline,
                collection=bool(candidate.get("synthetic_collections")),
                calculations=facts["formulas"],
                conditions=conditions,
                dependencies=dependencies,
                output=returned,
                unresolved=len(ir["gaps"]),
                review_required=row["review_required"],
                witnessed_directions=sum(
                    bool(d) for hit in row["branches"].values() for d in hit.values()
                ),
            )
        )
    return result
