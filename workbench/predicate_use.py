"""Bind a set-presence argument back to a guarded projection and its whole caller."""

import re

from akg.knowledge import digest

from . import decision_cases, scalar_predicate, thresholds


def narrower_inputs(report, check, candidate, presence, guards):
    """Look only one value dependency below an earlier argument, at its int map."""
    calls = report["calls"]
    shared = candidate["evidence"]["sources"]["x"]
    role = candidate["roles"]["x"]
    for guard in guards:
        if (
            guard["transform"] != "value"
            or guard["parameter"] >= presence["parameter"]
            or calls[guard["site"]]["offset"] >= calls[presence["site"]]["offset"]
        ):
            continue
        first = calls[guard["site"]]["callee"]
        values = [v for v in check["values"] if v["method"] == first]
        if len(values) != 1:
            continue
        for dependency in values[0]["dependencies"]:
            second = report["units"][dependency["candidate"]]
            site = dependency["site"]
            if (
                calls[site]["caller"] != first
                or calls[site]["callee"] != second["entry"]
            ):
                continue
            reductions = [
                v
                for v in report["operand_sources"]
                if v["method"] == second["entry"]
                and v.get("kind") == "integer_reduction"
            ]
            if len(reductions) != 1:
                continue
            fold = reductions[0]
            mapped = fold["y"]
            rows = [
                v["y"]
                for v in check["pairs"]
                if v["method"] == second["entry"] and v["offset"] == fold["offset"]
            ]
            if len(rows) != 1:
                continue
            field = rows[0]
            path = field["path"]
            # The collector recognizes map_projection only for an exact parseInt loop.
            if (
                field["operand"] == "y"
                and all(field[k] == role[k] for k in scalar_predicate.ROLE)
                and all(field[k] == mapped[k] == shared[k] for k in ("column", "key"))
                and [mapped["put"], "map_projection", str(mapped["key"])]
                in report["facts"].get(mapped["helper"], [])
                and path
                and path == mapped["path"]
                and set(path) <= set(second["site_ids"])
                and calls[path[0]]["caller"] == second["entry"]
                and calls[path[0]]["callee"] == calls[shared["path"][0]]["callee"]
                and path[1:] == shared["path"][1:]
            ):
                yield dict(
                    parameter=guard["parameter"],
                    code=role["code"],
                    field=role["field"],
                    unit=role["unit"],
                    column=field["column"],
                    integer_path=[guard["site"], site, *path],
                    long_path=[presence["site"], *shared["path"]],
                )


def consumers(report, check, candidates):
    """Follow actual helper arguments, without matching method names or titles."""
    by_entry = {p["evidence"]["entry"]: p for p in candidates}
    if not by_entry:
        return
    for unit in report["units"]:
        if by_entry.keys().isdisjoint(unit["dependencies"]):
            continue
        plan = decision_cases.derive(report, unit, check)
        if not plan:
            continue
        for guard in plan["guards"]:
            if guard["transform"] != "nonempty":
                continue
            source = report["units"][guard["candidate"]]["entry"]
            if source not in unit["dependencies"] or source not in by_entry:
                continue
            yield dict(
                producer=source,
                comparison=by_entry[source]["revision"],
                consumer=unit["entry"],
                decision=digest(plan),
                site=guard["site"],
                helper_offset=plan["call"],
                parameter=guard["parameter"],
                transform="nonempty",
                narrower=list(
                    narrower_inputs(
                        report, check, by_entry[source], guard, plan["guards"]
                    )
                ),
                early_exit_verified=False,
                executable=False,
            )


def points(boundary):
    """Fixed integer controls for the synthetic caller with a narrower first argument."""

    def smallest(flag):
        return min(
            (p for p in boundary["cases"] if p["selected"] is flag and p["x"] >= 0),
            key=lambda v: v["x"],
        )

    positive, negative = smallest(True), smallest(False)
    x, z, y = positive["x"], negative["x"], positive["y"]
    if y != negative["y"]:
        raise ValueError("expected common synthetic reference")
    a, b, both = ("A", x), ("B", z), [("A", y), ("B", y)]
    too_big = 2**31
    for key, rows, refs, margin, last in (
        ("empty", [], [], 1, 0),
        ("miss", [b], both, 1, 0),
        ("first", [a, b], both, 1, 0),
        ("last", [b, a], both, 1, 0),
        ("repeat", [a, a], both, 1, 0),
        ("absent_after_hit", [a, b], both[:1], 1, 0),
        ("zero_after_hit", [a, b], [*both, ("B", 0)], 1, 0),
        ("zero_replaced", [a, b], [("B", 0), *both], 1, 0),
        ("guard_first", [b, a], both[:1], 1, 0),
        ("unused_invalid", [a], [*both, ("C", too_big)], 1, 0),
        ("narrow_input", [a, ("B", too_big)], both, 1, 0),
        ("invalid_input", [a, ("B", 2**63)], both, 1, 0),
        ("prior_failure", [a, ("B", too_big)], both[:1], 1, 0),
        ("early_decision", [a, b], both, -1, 0),
        ("guard_before_decision", [a, b], both[:1], -1, 0),
        ("late_argument", [a, b], both, -1, too_big),
    ):
        yield dict(key=key, rows=rows, refs=refs, margin=margin, last=last)


def expected(candidate, point):
    """Derive the stop point for the bounded, synthetic three-argument control."""
    rows = point["rows"]
    selected = set()
    compared = 0
    outcome = "returned"
    if any(v > scalar_predicate.MAX_INT for _, v in point["refs"]):
        outcome = "number"
    else:
        ratings = dict(point["refs"])
        for key, value in rows:
            t = scalar_predicate.example(candidate, value, ratings.get(key))
            if t["outcome"] != "exact":
                outcome = t["outcome"]
                break
            compared += 1
            if t["selected"]:
                selected.add(key)
    earlier = any(v > scalar_predicate.MAX_INT for _, v in rows)
    if earlier:
        stop, outer = "before", "number"
    elif outcome != "returned":
        stop, outer = "producer", outcome
    elif point["last"] > scalar_predicate.MAX_INT:
        stop, outer = "after", "number"
    else:
        stop, outer = "none", "returned"
    return dict(
        key=point["key"],
        rows=len(rows),
        compared=compared,
        consumer_compared=0 if earlier else compared,
        producer=outcome,
        consumer=outer,
        stop=stop,
        presence=bool(selected) if outcome == "returned" else None,
        hidden_failure=bool(selected) and outcome != "returned",
    )


def receipt(item, report, unit, check):
    """Recompute controls from the same source, consumer, probe and metric revisions."""
    proof = item["predicate_use_experiment"]
    candidate = scalar_predicate.recover(report, unit, check)
    if not candidate or item["source"] != {"kind": "synthetic"}:
        return
    bindings = list(consumers(report, check, [candidate]))
    if len(bindings) != 1:
        return
    (binding,) = bindings
    if (
        binding["parameter"] != 1
        or len(binding["narrower"]) != 1
        or binding["narrower"][0]["parameter"] != 0
        or set(proof)
        != {
            "schema",
            "observer",
            "binding",
            "predicate_trial",
            "trials",
            "executable",
            "published",
        }
        or proof["schema"] != "akg.predicate-use/1"
        or proof["observer"] != item["observer"]
        or proof["binding"] != digest(binding)
        or proof["predicate_trial"] != digest(item["predicate_experiment"])
        or proof["executable"] is not False
        or proof["published"] is not False
    ):
        return
    boundary = thresholds.derive(report, unit, thresholds.fields(check))
    cases = list(points(boundary))
    trials = proof["trials"]
    if len(trials) != len(cases) or len({t["receipt"] for t in trials}) != len(cases):
        return
    summary = []
    for trial, point in zip(trials, cases, strict=True):
        prediction = expected(candidate, point)
        if (
            set(trial) != {"point", "result", "receipt"}
            or trial["point"] != digest([binding, point])
            or digest(trial["result"]) != digest(prediction)
            or not re.fullmatch("[a-f0-9]{64}", trial["receipt"])
        ):
            return
        summary.append(prediction)
    return dict(
        revision=digest(proof),
        binding=binding,
        cases=summary,
        executable=False,
        published=False,
    )
