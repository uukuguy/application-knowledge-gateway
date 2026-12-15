"""Compare only the matched inputs at a single returned helper call."""

from itertools import combinations
from .recovery import walk


def mode(node):
    if node["op"] == "call" and "unit" in node:
        return "value"
    if node["op"] == "choose":
        test, yes, no = node["children"]
        if test["op"] == "is_empty" and yes["op"] == no["op"] == "literal":
            return {(0, 1): "nonempty", (1, 0): "empty"}.get(
                (yes["value"], no["value"]), "expression"
            )
    return "expression"


def sources(report, describe, caller, expr, *, nested=False):
    result = []
    seen = set()
    for _, n in walk(expr):
        if "unit" not in n:
            continue
        target, site = n["unit"], n["site"]
        parent = report["units"][caller]
        if not (
            type(target) is int
            and 0 <= target < len(report["units"])
            and type(site) is int
            and site in parent["site_ids"]
            and report["calls"][site]["caller"] == parent["entry"]
            and report["calls"][site]["offset"] == n["offset"]
            and report["calls"][site]["callee"]
            == n["callee"]
            == report["units"][target]["entry"]
        ):
            raise ValueError("unbound helper input")
        if (target, site) in seen:
            continue
        seen.add((target, site))
        ev = describe(target) if describe else {}
        root = report["returns"].get(n["callee"], {}).get("root")
        row = dict(
            candidate=target,
            site=site,
            formulas=ev.get("formulas", []),
            fields=ev.get("checked_fields", []),
        )
        if root and root["op"] == "return_value":
            child = root["children"][0]
            row["operation"] = child["op"]
            if not nested:
                row["upstream"] = sources(report, describe, target, child, nested=True)
        else:
            row["gap"] = True
        result.append(row)
    return result


def bind(report, index, args, describe=None):
    unit = report["units"][index]
    root = report["returns"][unit["entry"]]["root"]
    if root["op"] != "return_value" or root["children"][0]["op"] != "static_call":
        return
    helper = root["children"][0]
    if not any(
        h["offset"] == helper["offset"] and h["method"] == helper["callee"]
        for h in unit.get("value_helpers", ())
    ):
        raise ValueError("unbound returned helper")
    inputs = []
    for p, (arg, term) in enumerate(zip(args, helper["children"], strict=True)):
        producers = sources(report, describe, index, term)
        if (
            arg["parameter"] != p
            or arg["call"] != helper["offset"]
            or sorted((r["candidate"], r["site"]) for r in producers)
            != [(s["candidate"], s["site"]) for s in arg["sources"]]
        ):
            raise ValueError("changed argument binding")
        inputs.append(
            dict(
                parameter=p,
                transform=mode(term),
                formula=arg["formula"],
                producers=producers,
            )
        )
    return dict(call=helper["offset"], inputs=inputs)


def contrasts(trials):
    """Avoid attributing differences when several arguments change together."""
    changes, same = [], []
    for i, j in combinations(range(len(trials)), 2):
        a, b = trials[i], trials[j]
        if any(c["outcome"] != "returned" or not c["path_checked"] for c in (a, b)):
            continue
        if not a["arguments"] or any(len(t) != 3 for t in a["arguments"]):
            continue
        changed = [
            arg[1]
            for arg, other in zip(a["arguments"], b["arguments"], strict=True)
            if arg[2] != other[2]
        ]
        if len(changed) == 1:
            changes.append(
                dict(
                    cases=[i, j],
                    parameter=changed[0],
                    result_changed=a["result"] != b["result"],
                )
            )
        if not changed and [v[0] for v in a["reads"]] != [v[0] for v in b["reads"]]:
            same.append(dict(cases=[i, j], result_changed=a["result"] != b["result"]))
    return dict(single_changes=changes, same_arguments=same)


def checked(item, report, unit):
    """Old ungrouped trials can still be read, but carry no cross-case claims."""
    grouped = any("group" in a for c in item["cases"] for a in c["arguments"])
    groups = {}
    trials = []
    for case in item["cases"]:
        comparisons = [t for t in case["comparisons"] if t["kind"] == "arguments"]
        args = case["arguments"]
        if not (comparisons or args or grouped):
            continue
        entry = report["returns"][unit["entry"]]["root"]
        helper = entry["children"][0]
        if not (
            entry["op"] == "return_value"
            and helper["op"] == "static_call"
            and item["source"] == {"kind": "synthetic"}
            and any(
                h["offset"] == helper["offset"] and h["method"] == helper["callee"]
                for h in unit.get("value_helpers", ())
            )
            and len(comparisons) == 1
            and len(args) == len(helper["children"])
        ):
            raise ValueError("missing returned helper")
        comp = comparisons[0]
        if not (
            comp["method"] == helper["callee"]
            and comp["offset"] == helper["offset"]
            and comp["expected_count"] == comp["observed_count"] == 1
            and comp["match"] is True
            and case["path_matches"] is True
            and case["status"] == "match"
        ):
            raise ValueError("unverified helper arguments")
        vector = []
        for i, a in enumerate(args):
            if not (
                a["method"] == helper["callee"]
                and type(a["call"]) is int
                and a["call"] == helper["offset"]
                and type(a["parameter"]) is int
                and a["parameter"] == i
                and a["matched"] is True
            ):
                raise ValueError("helper parameter mismatch")
            if grouped:
                group = a.get("group")
                seen = groups.setdefault(i, set())
                if type(group) is not int or not 0 <= group <= len(seen):
                    raise ValueError("invalid argument group")
                seen.add(group)
                vector.append([a["call"], i, group])
        if grouped:
            trials.append(
                dict(
                    arguments=vector,
                    path_checked=True,
                    outcome=case["outcome"],
                    reads=[[r["path"]] for r in case["reads"]],
                    result=case["synthetic_result"],
                )
            )
    return contrasts(trials) if trials else None


def missing_links(report, flow, hints, metrics):
    """A presence bit and separate scalar reads do not carry a common row ID."""
    if not flow:
        return []
    from . import thresholds

    labels = {h["term"]: h["label"] for h in hints}
    markers, scalars = [], []
    for arg in flow["inputs"]:
        if len(arg["producers"]) != 1:
            continue
        source = arg["producers"][0]
        unit = report["units"][source["candidate"]]
        own = [m for m in metrics if m["method"] == unit["entry"]]
        if not own or not all(
            m["term"] in labels
            and m["path"]
            and set(m["path"]) <= set(unit["site_ids"])
            for m in own
        ):
            continue
        if arg["transform"] in ("empty", "nonempty"):
            plan = thresholds.derive(report, unit, own)
            if not plan:
                continue
            (key,) = [
                m for m in own if m["operand"] == "x" and m["offset"] == plan["offset"]
            ]
            markers.append((arg["parameter"], key))
        elif (
            arg["transform"] == "value"
            and not source.get("upstream")
            and not source.get("gap")
        ):
            if all(
                m.get("operand") == "scalar"
                and m["identity"] is None
                and m["key"] is None
                for m in own
            ):
                scalars.append((arg["parameter"], own))
    result = []
    for which, key in markers:
        for index, reads in scalars:
            if any(
                m["term"] == key["term"] or m["path"][0] == key["path"][0]
                for m in reads
            ):
                continue
            result.append(
                dict(
                    marker=which,
                    scalar=index,
                    contributors=[labels[key["term"]]],
                    objects=sorted({labels[m["term"]] for m in reads}),
                    fields=sorted({m["field"] for m in reads}),
                )
            )
    return result
