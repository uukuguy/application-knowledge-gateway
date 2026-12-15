"""Compare the witnessed rules of two scans. No comparison authorizes execution."""

from collections import defaultdict, deque

from akg.knowledge import digest

from .recovery import SCHEMA


def differences(left, right):
    """Keep a before and after citation even if both happen to have the same offset."""
    a, b = [{c["id"]: c for c in ir["clauses"]} for ir in (left, right)]
    changed = []
    for key in sorted(a.keys() | b.keys()):
        old, new = a.get(key), b.get(key)
        if not old or not new or digest(old["value"]) != digest(new["value"]):
            row = new or old

            def cited(ir, item):
                if item:
                    return dict(item, origin=ir["origins"][item["source"]["method"]])

            changed.append(
                dict(
                    id=key,
                    kind=row["kind"],
                    before=cited(left, old),
                    after=cited(right, new),
                )
            )
    return changed


def graph(program):
    result = {}
    for item in program["units"]:
        ir = item["logic"]
        entry = ir["entry"]
        if (
            entry in result
            or ir["schema"] != SCHEMA
            or ir["report"] != program["report"]
            or ir["executable"] is not False
        ):
            raise ValueError("unbound or duplicate logic definition")
        result[entry] = ir
    return result


def compare(before, after):
    """Report both observed changes and uncertainties. Traverse both old and new edges."""
    if before["scope"] != after["scope"]:
        raise ValueError(
            "incomparable scan scopes: application, anchors, exclusions or policy changed"
        )
    old, new = graph(before), graph(after)
    reverse = defaultdict(dict)
    for name, version in (("before", old), ("after", new)):
        for consumer, ir in version.items():
            for edge in ir["dependencies"]:
                target = edge["entry"]
                if target not in version:
                    raise ValueError("unresolved dependency reference")
                reverse[target].setdefault(consumer, {}).setdefault(name, []).append(
                    edge
                )
    rows = {}
    for entry in sorted(old.keys() | new.keys()):
        a, b = old.get(entry), new.get(entry)
        changes = differences(a, b) if a and b else []
        if not a:
            status = "added"
        elif not b:
            status = "removed"
        elif (a["gaps"] or b["gaps"]) and (
            not changes
            or not any(
                d["before"]
                and d["after"]
                and d["kind"]
                in ("return", "helper", "branch", "repair", "operand", "predicate")
                for d in changes
            )
        ):
            # A disappearing expression can mean lost coverage, not removed logic.
            status = "unassessed"
        elif changes:
            status = "direct"
        elif a["evidence"] != b["evidence"]:
            status = "evidence_only"
        else:
            status = "same_observation"

        def stamp(ir):
            if not ir:
                return None
            return dict(
                observed=ir["observed"], evidence=ir["evidence"], gaps=ir["gaps"]
            )

        rows[entry] = dict(
            entry=entry,
            status=status,
            changes=changes,
            before=stamp(a),
            after=stamp(b),
            affected_by=[],
        )

    # For each source retain one shortest path per consumer. A path is a reason to
    # recheck a result, not proof of any difference in observed outputs.
    remaining = 100000
    for origin, row in rows.items():
        if row["status"] not in ("direct", "added", "removed", "unassessed"):
            continue
        pending = deque([(origin, [])])
        seen = {origin}
        while pending:
            node, path = pending.popleft()
            for consumer, revisions in sorted(reverse[node].items()):
                if consumer in seen:
                    continue
                seen.add(consumer)
                route = path + [dict(producer=node, consumer=consumer, **revisions)]
                remaining -= len(route)
                if remaining < 0:
                    raise ValueError("impact trace too large, narrow the anchor scope")
                target = rows[consumer]
                tentative = row["status"] == "unassessed" or any(
                    edge["kind"] != "value"
                    for hop in route
                    for epoch in ("before", "after")
                    for edge in hop.get(epoch, [])
                )
                if target["status"] in (
                    "same_observation",
                    "evidence_only",
                    "possible_impact",
                ):
                    target["status"] = "possible_impact" if tentative else "affected"
                target["affected_by"].append(
                    dict(origin=origin, path=route, tentative=tentative)
                )
                pending.append((consumer, route))
    for row in rows.values():
        row["recheck"] = row["status"] not in ("same_observation", "evidence_only")
    return dict(
        schema="akg.logic-impact/1",
        executable=False,
        scope=before["scope"],
        before=before["report"],
        after=after["report"],
        source_checks=dict(before=before["source_check"], after=after["source_check"]),
        units=list(rows.values()),
        limits=[
            "observed_rules_only",
            "unverified_runtime_paths",
            "no_equivalence_claim",
        ],
    )
