"""Evidence for a second review, without changing any model decision or grade."""

from itertools import combinations
from akg.knowledge import digest
from .operator_boundaries import packet, validate


def walk(node):
    yield node
    for child in node.get("children", []):
        yield from walk(child)


def branch_counts(unit, cases, method, offsets):
    """A bytecode offset identifies a branch only inside its own method."""
    methods = unit["evidence_methods"]
    if method not in methods:
        return []
    index = methods.index(method)
    counts = {off: [0, 0] for off in offsets}
    for case in cases:
        if case.get("path_checked") is not True:
            continue
        for mid, off, jump, fall in case["branches"]:
            if mid == index and off in counts:
                counts[off][0] += jump
                counts[off][1] += fall
    return [
        dict(offset=off, jumped=j, fall_through=f)
        for off, (j, f) in sorted(counts.items())
    ]


def fallback_offsets(root):
    """A calculation uses an empty-value choice, not just an isolated parse."""
    for node in walk(root):
        if node.get("op") not in {"add", "subtract", "multiply", "divide"}:
            continue
        for child in walk(node):
            parts = child.get("children", [])
            if (
                child.get("op") == "choose"
                and len(parts) == 3
                and parts[0].get("op") == "is_empty"
                and parts[1] != parts[2]
            ):
                yield child["offset"]


def delegated(root):
    children = root.get("children", [])
    if (
        root.get("op") == "return_value"
        and len(children) == 1
        and children[0].get("op") == "static_call"
    ):
        return children[0]
    return None


def contrasts(cases, call=None):
    """Only compare equality groups within one entry. Never compare raw magnitudes."""
    valid = [
        (i, c)
        for i, c in enumerate(cases)
        if c.get("path_checked") is True
        and c["outcome"] == "returned"
        and c["result"] is not None
    ]
    for (i, a), (j, b) in combinations(valid, 2):
        if a["params"] != b["params"]:
            continue
        pair = dict(cases=[i, j], same_result=a["result"] == b["result"])
        if call is None:
            left, right = ([p for p, _, _ in case["reads"]] for case in (a, b))
            if left != right:
                yield dict(**pair, paths=[left, right])
            elif (
                len(
                    delta := [
                        n
                        for n, (x, y) in enumerate(
                            zip(a["reads"], b["reads"], strict=True)
                        )
                        if x != y
                    ]
                )
                == 1
            ):
                yield dict(**pair, changed_read=left[delta[0]])
        else:
            values = [
                [(idx, value) for off, idx, value in c["arguments"] if off == call]
                for c in (a, b)
            ]
            x, y = map(dict, values)
            if (
                len(x) != len(values[0])
                or len(y) != len(values[1])
                or x.keys() != y.keys()
            ):
                continue
            delta = [n for n in x if x[n] != y[n]]
            if len(delta) == 1:
                yield dict(**pair, changed_parameter=delta[0])


def require_trial(report, trial):
    if (
        trial["report"] != digest(report)
        or trial["package"] != report["package_sha256"]
        or trial["production_verified"] is not False
    ):
        raise ValueError("unbound synthetic observations")


def inspect(report, request, trial, audits):
    """Inspect validated masked reviews, with no independently bound formula columns."""
    require_trial(report, trial)
    data = packet(request)
    first = validate(data, audits["boundaries"]["response"])
    final = validate(data, audits["adjudication"]["response"])
    decisions = {(r["unit"], r["call"]): r for r in final}
    if len(decisions) != len(final):
        raise ValueError("ambiguous boundary")
    flags = []
    active = {"rule", "composite"}
    for item in request["items"]:
        i = item["id"]
        unit = report["units"][i]
        entry = unit["entry"]
        root = report["returns"].get(entry, {}).get("root") or {}
        cases = trial["units"][i]
        row = decisions.get((i, None))
        if not row:
            continue
        context = dict(
            unit=i,
            entry=entry,
            boundary=row["id"],
            prior=first[row["id"]]["kind"],
            final=row["kind"],
            formula=row["formula"],
            basis=row["basis"],
            gap=row["gap"],
        )
        offsets = set(fallback_offsets(root))
        if offsets and row["kind"] == "support":
            flags.append(
                dict(
                    **context,
                    reason="fallback_calculation",
                    branches=branch_counts(unit, cases, entry, offsets),
                    contrasts=list(contrasts(cases)),
                    consumers=[r["id"] for r in request["items"] if i in r["consumes"]],
                )
            )
        call = delegated(root)
        if not call or row["kind"] not in active:
            continue
        helper = decisions.get((i, call["offset"]))
        if not helper:
            continue
        method = call["callee"]
        tree = report["returns"].get(method, {}).get("root") or {}
        branches = {n["offset"] for n in walk(tree) if n.get("op") == "choose"}
        if not branches:
            continue
        flags.append(
            dict(
                **context,
                reason="delegated_duplicate"
                if helper["kind"] in active
                else "delegated_owner",
                call=call["offset"],
                method=method,
                helper=helper["id"],
                helper_kind=helper["kind"],
                helper_formula=helper["formula"],
                contrasts=list(contrasts(cases, call["offset"])),
                branches=branch_counts(unit, cases, method, branches),
            )
        )
    # This fixture passes no field bindings to review.packet. Directory terms are hypotheses.
    fields = []
    for stage in ("static", "supplement"):
        for row in audits[stage]["response"]["items"]:
            item = request["items"][row["id"]]
            if item["id"] != row["id"]:
                raise ValueError("wrong evidence order")
            if row["axes"][1] == "已定位" and not item["evidence"]["checked_fields"]:
                fields.append(
                    dict(
                        stage=stage, unit=row["id"], axis=row["axes"][1], gap=row["gap"]
                    )
                )
    return dict(
        report=digest(report),
        trial=digest(trial),
        audit=digest(audits),
        executable=False,
        production_verified=False,
        boundaries=flags,
        fields=fields,
    )


def comparison_inputs(report, request, trial):
    """All candidate boundaries, without selecting on prior predictions or fixture names."""
    from copy import deepcopy

    require_trial(report, trial)
    control = packet(request)
    treatment = deepcopy(control)
    for row, observed in zip(control["items"], treatment["items"], strict=True):
        i = row["unit"]
        unit = report["units"][i]
        method = unit["entry"]
        root = report["returns"].get(method, {}).get("root") or {}
        call = delegated(root)
        if call is not None and row["call"] is None:
            observed["delegates"] = row["delegates"] = call["offset"]
        if row["call"] is not None:
            targets = {
                n["callee"]
                for n in walk(root)
                if n.get("op") == "static_call" and n.get("offset") == row["call"]
            }
            if len(targets) != 1:
                continue
            method = targets.pop()
            root = report["returns"].get(method, {}).get("root") or {}
        offsets = {n["offset"] for n in walk(root) if n.get("op") == "choose"}
        cases = trial["units"][i]
        observations = branch_counts(unit, cases, method, offsets)
        pairs = list(contrasts(cases, row["call"]))
        if observations or pairs:
            observed["synthetic"] = dict(
                branches=observations, entry_result_pairs=pairs
            )
    return control, treatment
