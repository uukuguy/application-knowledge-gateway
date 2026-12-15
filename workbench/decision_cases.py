"""Bounded counterexamples for a returned, pure decision over typed arguments.

Only verified parameter comparisons and code leaves qualify. Enumerate a small
truth table for review. Never load a class or accept an expression to run.
"""

from itertools import product
from operator import eq, ne
import re

from akg.knowledge import digest
from . import argument_evidence, expressions, thresholds

COMPARE = dict(thresholds.OPERATIONS, eq=eq, ne=ne)
INVERSE = dict(thresholds.SKIP, eq="ne", ne="eq")
INT_MIN = -(2**31)


def predicate(test, kinds, facts):
    op, pc = test["op"], test["offset"]
    if op not in COMPARE or len(test.get("children", ())) != 2:
        return
    left, right = test["children"]
    absolute = left["op"] == "abs"
    if absolute:
        if (
            len(left["children"]) != 1
            or [left["offset"], "operation", "absolute"] not in facts
        ):
            return
        left = left["children"][0]
    index, limit = left.get("value"), right.get("value")
    if not (
        left["op"] == "parameter"
        and type(index) is int
        and 0 <= index < len(kinds)
        and right["op"] == "literal"
        and type(limit) is int
        and -32768 <= limit <= 32767
    ):
        return
    if kinds[index] == "Z" and (absolute or limit != 0 or op not in ("eq", "ne")):
        return
    jumps = [v for at, k, v in facts if at == pc and k == "jump"]
    if len(jumps) != 1 or not jumps[0].startswith(INVERSE[op] + ":"):
        return
    if (limit != 0 or right["offset"] != pc) and [
        right["offset"],
        "constant",
        str(limit),
    ] not in facts:
        return
    return dict(
        offset=pc, parameter=index, absolute=absolute, comparison=op, constant=limit
    )


def structure(report, unit, flow):
    """Recover the order and both successors without assuming a branch priority."""
    entry = unit["entry"]
    root = report["returns"].get(entry, {}).get("root", {})
    if root.get("op") != "return_value" or not flow:
        return
    call = root["children"][0]
    if call["op"] != "static_call" or call["offset"] != flow["call"]:
        return
    method = call["callee"]
    match = re.search(r":\(([IZ]{1,3})\)Ljava/lang/String;$", method)
    if not match or {"method": method, "offset": call["offset"]} not in unit.get(
        "value_helpers", ()
    ):
        return
    kinds = match[1]
    if len(flow["inputs"]) != len(kinds) or len(call["children"]) != len(kinds):
        return
    book = report["states"]["book"]
    conditions = {}
    paths = []
    todo = [(report["returns"][method]["root"], [])]
    while todo:
        node, path = todo.pop()
        children = node.get("children", ())
        if node["op"] == "return_value" and len(children) == 1:
            code = children[0]
            if not (
                code["op"] == "state_code"
                and code["book"] == book["revision"]
                and type(code["value"]) is int
                and 0 <= code["value"] < book["size"]
            ):
                return
            paths.append(dict(path=path, result=code["value"]))
            continue
        if node["op"] != "choose" or len(children) != 3 or len(path) >= len(kinds):
            return
        test, yes, no = children
        cond = predicate(test, kinds, report["facts"][method])
        pc = node["offset"]
        if not cond or cond["offset"] != pc or (path and pc <= path[-1][0]):
            return
        if conditions.setdefault(pc, cond) != cond:
            return
        todo.extend([(no, path + [[pc, False]]), (yes, path + [[pc, True]])])
    # Restrict the grid to one comparison per argument, with both outcomes.
    guards = sorted(conditions.values(), key=lambda c: c["offset"])
    if sorted(g["parameter"] for g in guards) != list(range(len(kinds))):
        return
    return method, kinds, guards, paths


def bind_guards(report, flow, structure, values):
    """Bind each constant to a single producer through its parameter slot."""
    _, kinds, guards, _ = structure
    result = []
    for g in guards:
        idx = g["parameter"]
        arg = flow["inputs"][idx]
        if arg["parameter"] != idx or len(arg["producers"]) != 1:
            return
        source = arg["producers"][0]
        candidate = source["candidate"]
        row = dict(
            g, candidate=candidate, site=source["site"], transform=arg["transform"]
        )
        if kinds[idx] == "Z":
            if arg["transform"] not in ("nonempty", "empty"):
                return
        else:
            item = values(candidate)
            if not item or arg["transform"] != "value":
                return
            output = item["output"]
            method = report["units"][candidate]["entry"]
            reads = item["reads"]
            if not (
                output.get("unit")
                and output.get("quantity")
                and reads
                and item["offset"] == report["returns"][method]["root"]["offset"]
                and all(
                    r["unit"] == output["unit"]
                    and r["quantity"] == output["quantity"]
                    and r["path"]
                    and set(r["path"]) <= set(report["units"][candidate]["site_ids"])
                    for r in reads
                )
            ):
                return
            row.update(
                unit=output["unit"],
                quantity=output["quantity"],
                fields=sorted({r["field"] for r in reads}),
            )
        result.append(row)
    return result


def points(g):
    if g["transform"] != "value":
        return [0, 1]
    n = g["constant"]
    grid = {n - 1, n, n + 1}
    if g["absolute"]:
        grid |= {-v for v in grid} | {0, INT_MIN}
    return sorted(grid)


def example(guards, paths, args):
    flags = {}
    for g in guards:
        v = args[g["parameter"]]
        if g["absolute"] and v != INT_MIN:
            v = abs(v)
        flags[g["offset"]] = COMPARE[g["comparison"]](v, g["constant"])
    (active,) = [
        leaf for leaf in paths if all(flags[pc] == value for pc, value in leaf["path"])
    ]
    return dict(arguments=list(args), **active)


def derive(report, unit, check):
    codes = check.get("state_codes")
    if not codes or report.get("states", {}).get("book") != {
        "revision": digest(codes),
        "size": len(codes),
    }:
        return
    entry = unit["entry"]
    if not unit.get("value_helpers") or not report["returns"].get(entry, {}).get(
        "root"
    ):
        return
    args = list(
        expressions.state_arguments(
            [
                dict(
                    role="entry",
                    kind="return_expression",
                    root=report["returns"][entry]["root"],
                )
            ],
            [dict(role="helper", method=h["method"]) for h in unit["value_helpers"]],
        )
    )
    if not args:
        return
    flow = argument_evidence.bind(
        report,
        report["units"].index(unit),
        args,
    )
    shape = structure(report, unit, flow)
    if not shape:
        return

    def values(index):
        method = report["units"][index]["entry"]
        group = [v for v in check["values"] if v["method"] == method]
        return group[0] if len(group) == 1 else None

    guards = bind_guards(report, flow, shape, values)
    if not guards or check["report"] != digest(report):
        return
    method, kinds, _, paths = shape
    domains = [points(g) for g in sorted(guards, key=lambda g: g["parameter"])]
    if any(len(group) > 8 for group in domains) or len(kinds) > 3:
        return
    cases = [example(guards, paths, args) for args in product(*domains)]
    if any(not any(case["path"] == leaf["path"] for case in cases) for leaf in paths):
        return
    return dict(
        call=flow["call"],
        method=method,
        guards=guards,
        paths=paths,
        cases=cases,
        codes=codes,
        executable=False,
    )


def receipt(item, report, unit, check):
    """Bind the complete measured path to the locally recomputed decision table."""
    proof = item["decision_experiment"]
    plan = derive(report, unit, check)
    if not (
        plan
        and item["source"] == {"kind": "synthetic"}
        and set(proof)
        == {
            "schema",
            "report",
            "entry",
            "observer",
            "plan",
            "trials",
            "executable",
            "production_verified",
        }
        and proof["schema"] == "akg.synthetic-decision/1"
        and all(proof[k] == item[k] for k in ("report", "entry", "observer"))
        and proof["executable"] is False
        and proof["production_verified"] is False
        and proof["plan"] == digest(plan)
        and len(proof["trials"])
        == len(plan["cases"])
        == len({t["receipt"] for t in proof["trials"]})
    ):
        return
    for point, trial in zip(plan["cases"], proof["trials"], strict=True):
        if not (
            set(trial) == {"point", "receipt", "path", "result", "arguments"}
            and re.fullmatch("[0-9a-f]{64}", trial["receipt"])
            and trial["point"] == digest(point)
            and digest({k: trial[k] for k in point}) == trial["point"]
        ):
            return
    return dict(plan, revision=digest(proof))
