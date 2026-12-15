"""Recover one typed comparison inside a collection-producing application method."""

from math import gcd
import re

from akg.knowledge import digest
from . import thresholds

MAX_LONG = 2**63 - 1
MAX_INT = 2**31 - 1
ROLE = ("term", "identity", "code", "field", "unit", "quantity")


def recover(report, unit, check):
    """Consume independent field bindings and a guarded, signed-long JVM expression."""
    if not check:
        return
    plan = thresholds.derive(report, unit, thresholds.fields(check))
    if not plan or check.get("report") != digest(report):
        return
    entry, pc = unit["entry"], plan["offset"]
    pairs = [p for p in check["pairs"] if p["method"] == entry and p["offset"] == pc]
    if len(pairs) != 1:
        return
    pair = pairs[0]
    roles, sources = {}, {}
    for side in ("x", "y"):
        field = pair[side]
        path = field["path"]
        if (
            field["operand"] != side
            or not all(field.get(k) for k in ROLE)
            or not path
            or not set(path) <= set(unit["site_ids"])
        ):
            return
        calls = [report["calls"][i] for i in path]
        if (
            calls[0]["caller"] != entry
            or any(a["callee"] != b["caller"] for a, b in zip(calls, calls[1:]))
            or calls[-1]["callee"] not in unit["anchors"]
        ):
            return
        roles[side] = {k: field[k] for k in ROLE}
        sources[side] = dict(
            path=path,
            anchor=calls[-1]["callee"],
            key=field["key"],
            column=field["column"],
        )
    if sources["x"]["path"] == sources["y"]["path"]:
        return
    a, b = plan["factors"]
    operation = dict(
        kind="scaled_absolute_comparison",
        factors=[a, b],
        comparison=plan["comparison"],
        operands=["signed_long", "positive_int"],
        arithmetic="signed_long",
        output="boolean",
    )
    # Ratio equality alone is not equivalence under fixed-width multiplication.
    g = gcd(a, b)
    candidate = digest([operation, roles])
    evidence = dict(
        report=check["report"],
        package=report["package_sha256"],
        entry=entry,
        offset=pc,
        metrics=digest({k: v for k, v in check.items() if k != "revision"}),
        sources=sources,
    )
    return dict(
        schema="akg.predicate-slice/1",
        definition=operation,
        roles=roles,
        evidence=evidence,
        predicate=candidate,
        ratio=[a // g, b // g],
        revision=digest([candidate, evidence]),
        # Preserve exact integers even when a report is opened by a browser.
        max_magnitude=str(MAX_LONG // a),
        max_reference=str(MAX_INT),
        executable=False,
        published=False,
    )


def example(candidate, x, y):
    """Derive a JVM expectation and the domain of a separate exact calculation."""
    op = candidate["definition"]
    a, b = op["factors"]
    relation = thresholds.OPERATIONS[op["comparison"]]
    point = dict(x=str(x), y=None if y is None else str(y))
    # The reference map is parsed first. Guarding its lookup precedes parsing x.
    if y is None:
        return dict(**point, outcome="guard", stop="missing")
    if not -MAX_INT - 1 <= y <= MAX_INT:
        return dict(**point, outcome="number", stop="reference_range")
    if y <= 0:
        return dict(**point, outcome="guard", stop="nonpositive")
    if not -MAX_LONG - 1 <= x <= MAX_LONG:
        return dict(**point, outcome="number", stop="value_range")
    product = abs(x) * a
    wrapped = ((product + 2**63) % 2**64) - 2**63
    return dict(
        **point,
        outcome="exact" if product <= MAX_LONG else "overflow",
        selected=relation(wrapped, y * b),
        unbounded=relation(product, y * b),
    )


def points(candidate):
    """Include equality, its neighbors, type limits and the first overflowing product."""
    a, b = candidate["ratio"]
    limit = int(candidate["max_magnitude"])
    y = 2 * a
    values = (
        0,
        2 * b - 1,
        2 * b,
        2 * b + 1,
        -2 * b,
        limit,
        -limit,
        limit + 1,
        -limit - 1,
        MAX_LONG,
        -MAX_LONG - 1,
        MAX_LONG + 1,
    )
    pairs = [(x, y) for x in values] + [(1, k) for k in (0, -1, MAX_INT, MAX_INT + 1)]
    pairs.append((1, None))
    pairs.extend((MAX_LONG + 1, k) for k in (None, 0, -1, MAX_INT + 1))
    return [example(candidate, x, y) for x, y in dict.fromkeys(pairs)]


def receipt(item, report, unit, check):
    """Recheck this candidate, the ordered witnesses and the observed branch outcomes."""
    proof = item["predicate_experiment"]
    candidate = recover(report, unit, check)
    if (
        not candidate
        or item["source"] != {"kind": "synthetic"}
        or set(proof)
        != {
            "schema",
            "revision",
            "observer",
            "module",
            "trials",
            "executable",
            "published",
        }
        or proof["schema"] != "akg.predicate-trial/1"
        or proof["revision"] != candidate["revision"]
        or proof["observer"] != item["observer"]
        or not re.fullmatch("[0-9a-f]{64}", proof["module"])
        or proof["executable"] is not False
        or proof["published"] is not False
    ):
        return
    cases = points(candidate)
    trials = proof["trials"]
    if len(cases) != len(trials) or len({t["receipt"] for t in trials}) != len(cases):
        return
    for point, trial in zip(cases, trials, strict=True):
        if (
            set(trial) != {"point", "receipt", "outcome", "selected", "accepted"}
            or not re.fullmatch("[0-9a-f]{64}", trial["receipt"])
            or trial["point"] != digest([proof["module"], candidate["revision"], point])
            or trial["outcome"] != point["outcome"]
            or trial["selected"] is not point.get("selected")
            or trial["accepted"] is not (point["outcome"] == "exact")
        ):
            return
    return dict(
        revision=digest(proof),
        candidate=candidate["revision"],
        module=proof["module"],
        inputs=[
            dict(
                name=side,
                path=candidate["evidence"]["sources"][side]["path"],
                **candidate["roles"][side],
            )
            for side in ("x", "y")
        ],
        max_magnitude=candidate["max_magnitude"],
        max_reference=candidate["max_reference"],
        cases=cases,
        executable=False,
        published=False,
    )
