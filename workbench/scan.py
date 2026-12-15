"""Bind read-only recovered logic to the exact imported unit and tool set."""

from akg.knowledge import digest

from . import argument_evidence, reader_usage, position_review, discovery_review
from .expressions import unit_view
from .formula import parameter_conditions
from .metric_checks import (
    scoped_metrics,
    scoped_attributes,
    scoped_pipeline,
    verified_codes,
)
from .queries import query_view
from . import recovery, claims, operation_scope, observations, operator_review


def operation(report, site, namespace):
    cls = report["classes"][site["caller"].split(".", 1)[0]]
    artifact = report["artifacts"][cls["artifact"]]
    call = dict(site, wrapper_depth=0, class_sha256=cls["sha256"])
    lineage = dict(
        jar_sha256=artifact["sha256"],
        jar_path=artifact["name"],
        anchor=site["callee"],
        calls=[call],
        skipped=len(report["gaps"]),
    )
    method = site["caller"].split(".")[1].split(":")[0]
    return dict(
        provider=namespace,
        name=method[:64] + "_" + digest(call)[:12],
        revision=digest(lineage),
        lineage=lineage,
    )


def matches(doc, report, unit, namespace):
    """A copied or rebound draft cannot inherit the import's data evidence."""
    entry = unit["entry"]
    if doc["knowledge"]["unit"] != namespace + "-" + digest(entry)[:16]:
        return False
    expected = [
        operation(report, report["calls"][i], namespace)
        for i in unit["site_ids"]
        if report["calls"][i]["callee"] in unit["anchors"]
    ]
    actual = doc.get("logic_ir", {}).get("tools", [])
    return bool(expected) and sorted(map(digest, expected)) == sorted(
        map(digest, actual)
    )


def dependencies(report, unit):
    """Retain only consumed results, not calls that merely share a bus reader."""
    item = report.get("returns", {}).get(unit["entry"], {})
    if "root" not in item:
        return []
    stack = [item["root"]]
    consumed = {}
    while stack:
        node = stack.pop()
        stack.extend(node.get("children", []))
        if "unit" not in node or node.get("op") not in ("call", "static_call"):
            continue
        i, j = node["unit"], node.get("site")
        if not (
            type(i) is int
            and 0 <= i < len(report["units"])
            and type(j) is int
            and j in unit["site_ids"]
            and 0 <= j < len(report["calls"])
        ):
            continue
        site = report["calls"][j]
        other = report["units"][i]["entry"]
        if (
            unit["entry"] == site["caller"]
            and other != unit["entry"]
            and site["callee"] == node["callee"] == other
            and site["offset"] == node["offset"]
        ):
            consumed[j] = dict(candidate=i, site=j, offset=site["offset"], entry=other)
    return [consumed[i] for i in sorted(consumed)]


def argument_flow(report, unit, view, metrics):
    args = view.get("state_decisions", {}).get("arguments")
    if not args:
        return

    def describe(index):
        method = report["units"][index]["entry"]
        return dict(
            formulas=[
                dict(kind=t["kind"], offset=t["offset"], formula=t["formula"])
                for t in view["trees"]
                if t["method"] == method and t["kind"] == "return_expression"
            ],
            checked_fields=sorted(
                {m["field"] for m in metrics if m["method"] == method}
            ),
        )

    return argument_evidence.bind(report, report["units"].index(unit), args, describe)


def result_scope(attributes, hints, inference):
    """Require agreement with this draft's scoped field checks and catalog revision."""
    evidence = inference.get("title_check")
    if not evidence or evidence.get("policy") != "akg.result-scope/1":
        return
    names = {h["term"]: h["label"] for h in hints}
    terms = {row["term"] for row in attributes}
    outputs = {row["term"] for row in attributes if row["role"] == "result"}
    if (
        len(outputs) < 2
        or not terms <= set(names)
        or evidence["required_refs"] != sorted(terms)
        or evidence["outputs"] != {key: names[key] for key in outputs}
    ):
        return
    return dict(
        outputs=[names[k] for k in sorted(outputs)],
        filters=[names[k] for k in sorted(terms - outputs)],
        reason=evidence.get("reason"),
        first_conflict=evidence.get("first_conflict"),
        decision=inference["decision"],
        audit=inference["audit"],
    )


def view_for(
    report,
    unit,
    revision,
    inference,
    knowledge,
    *,
    review=False,
    trial=None,
    receipt=None,
    comparison=None,
):
    refs = {(e["project"], e["ref"]) for e in knowledge["evidence"]}
    hints, metrics, inputs, attributes = [], [], {}, []
    if (
        ("AKG-LLM", inference.get("audit")) in refs
        and ("AKG-Catalog", inference.get("catalog")) in refs
        and position_review.bound(inference, knowledge["evidence"], unit["entry"])
    ):
        hints = [
            h
            for h in inference.get("source_hints", [])
            if h["catalog"] == inference["catalog"]
            and set(h["sites"]) <= set(unit["site_ids"])
        ]
        metrics = scoped_metrics(unit, inference)
        attributes = scoped_attributes(unit, inference)
        inputs = inference.get("query_inputs", {})
    codes = verified_codes(report, inference) if hints else ()
    view = unit_view(report, unit, revision, hints, metrics, attributes, codes)
    if "returns" in report:
        own = [
            dict(
                kind=t["kind"],
                offset=t["offset"],
                method=t["method"],
                formula=t["formula"],
            )
            for t in view["trees"]
            if t["role"] in ("entry", "helper")
        ]
        gap = report["returns"].get(unit["entry"], {}).get("gap")
        view["derived"] = dict(
            schema="akg.logic-evidence/1",
            report=revision,
            entry=unit["entry"],
            status=("partial" if gap else "return") if own else "gap",
            return_gap=gap,
            formulas=own,
            dependencies=dependencies(report, unit),
            executable=False,
        )
        if assessment := discovery_review.bound(inference, knowledge, unit["entry"], revision):
            view["derived"]["discovery_review"] = assessment
            if isinstance(inference.get("model"), str):
                view["derived"]["discovery_model"] = inference["model"]
        if "query_paths" in unit:
            query = query_view(report, unit, inputs, hints)
            view["derived"]["query"] = query
            if own and (
                query["gaps"]
                or any("gap" in row or "label_gap" in row for row in query["reads"])
            ):
                view["derived"]["status"] = "partial"
        if attributes:
            view["derived"]["attributes"] = attributes
            condition = parameter_conditions(attributes)
            if condition:
                view["derived"]["filter"] = condition
            scope = result_scope(attributes, hints, inference)
            if scope:
                view["derived"]["result_scope"] = scope
        title = inference.get("title_check") or {}
        policy = title.get("policy")
        if policy in operation_scope.VERSIONS:
            bound = operation_scope.scope(
                report, unit, hints, metrics, attributes, policy
            )
            if bound and all(title.get(k) == v for k, v in bound.items()):
                view["derived"]["operation_scope"] = dict(
                    bound,
                    decision=inference["decision"],
                    audit=inference["audit"],
                    reason=title.get("reason"),
                    first_conflict=title.get("first_conflict"),
                )
        functions = [
            s
            for s in report.get("functions", {}).get("sites", [])
            if s["caller"] == unit["entry"]
        ]
        if functions:
            view["derived"]["functions"] = functions
        if "state_decisions" in view:
            view["derived"]["state_decisions"] = view["state_decisions"]
            if flow := argument_flow(report, unit, view, metrics):
                view["derived"]["argument_flow"] = flow
        ordered = unit["entry"] in report.get("ordered_rows", {}).get("patterns", {})
        if functions or ordered or "state_decisions" in view:
            pipeline = scoped_pipeline(unit, inference) if hints else None
            if pipeline:
                view["derived"]["pipeline"] = pipeline
                if (
                    ordered
                    and pipeline.get("kind") == "append_rows"
                    and inference["metric_check"]["report"] == revision
                ):
                    candidate = operator_review.review(
                        report, unit, inference["metric_check"]
                    )
                    if candidate["reason"] == "eligible":
                        view["derived"]["ordered_candidate"] = candidate
        if comparison:
            view["derived"]["catalog_review"] = comparison
        experiments = (
            inference.get("experiments")
            if hints and inference.get("metric_check")
            else None
        )
        if review or experiments:
            ir = recovery.project(report, unit, revision, view)
        if experiments:
            verified = observations.project(
                experiments, report, unit, ir, inference["metric_check"]
            )
            if verified:
                derived = view["derived"]
                derived["observations"] = verified

                # Current read-only constraints are separate from the original
                # title policy. Never relabel a draft when the policy changes.
                def constraint(index):
                    return operation_scope.scope(
                        report, report["units"][index], hints, metrics, attributes
                    )

                current = constraint(report["units"].index(unit))
                if current and "unlinked_scalar" in current:
                    derived["unlinked_scalar"] = current["unlinked_scalar"]
                if flow := derived.get("argument_flow"):
                    limits = operation_scope.inherited_limits(
                        flow["inputs"], constraint
                    )
                    if limits:
                        derived["input_limits"] = limits
                    if missing := argument_evidence.missing_links(
                        report, flow, hints, metrics
                    ):
                        derived["missing_links"] = missing
                view["derived"]["operator_review"] = operator_review.review(
                    report, unit, inference["metric_check"]
                )
        if review:
            if positions := reader_usage.panels(report, revision).get(unit["entry"]):
                view["derived"]["reader_usage"] = position_review.for_entry(
                    positions, inference, knowledge, unit["entry"]
                )
            view["review"] = dict(
                card=recovery.knowledge(ir),
                origins=ir["origins"],
                checks=claims.assessment(
                    ir,
                    view,
                    trial=trial,
                    hints=hints,
                    metrics=metrics,
                    replayed=receipt
                    if receipt and receipt == report.get("package_sha256")
                    else None,
                ),
            )
    return view


def binding(key, doc, imported):
    if not imported:
        return
    ref, units, inference = imported
    report = inference.get("scan_report")
    if not report:
        return
    for evidence in doc["knowledge"]["evidence"]:
        name, entry = evidence["project"], evidence["item"]
        if (
            evidence["ref"] == ref
            and entry in units
            and digest([name, entry, ref])[:32] == key
            and matches(doc, report, units[entry], name)
        ):
            return name, units[entry]


def graph_evidence(doc, imported, bound, *, reader_cache=None):
    ref, units, inference = imported
    namespace, unit = bound
    report = inference["scan_report"]
    view = view_for(report, unit, ref, inference, doc["knowledge"])
    proof = view["derived"]
    if reader_cache is None:
        reader_cache = {}
    if ref not in reader_cache:
        reader_cache[ref] = reader_usage.panels(report, ref)
    if positions := reader_cache[ref].get(unit["entry"]):
        proof["reader_usage"] = position_review.for_entry(
            positions, inference, doc["knowledge"], unit["entry"]
        )
    key = (namespace, ref, inference["audit"], inference.get("catalog"))
    return key, dict(proof, candidate=inference["entry_ids"][unit["entry"]])
