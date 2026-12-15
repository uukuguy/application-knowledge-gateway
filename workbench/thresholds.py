"""Generate small integer witnesses for one verified absolute-value inequality.

These are deductions about the expression. A separately run JVM can check them.
No raw rows, application calls, or assertion of an operational limit.
"""

from math import gcd
from akg.knowledge import digest
import operator
import re

OPERATIONS = {
    "ge": operator.ge,
    "gt": operator.gt,
    "le": operator.le,
    "lt": operator.lt,
}
SKIP = {"ge": "lt", "gt": "le", "le": "gt", "lt": "ge"}


def factor(node, role):
    if node.get("op") != "mul" or len(node.get("children", ())) != 2:
        return
    arg, scale = node["children"]
    if role == "x":
        if arg.get("op") != "abs" or len(arg.get("children", ())) != 1:
            return
        arg = arg["children"][0]
    if arg != {"op": "unknown", "value": role} or scale.get("op") != "literal":
        return
    raw = scale.get("value")
    if isinstance(raw, str) and re.fullmatch(r"[1-9][0-9]{0,5}", raw):
        return int(raw)


def derive(report, unit, metrics):
    entry = unit["entry"]
    tree = report.get("returns", {}).get(entry, {}).get("root", {})
    if tree.get("op") != "return_value" or len(tree.get("children", ())) != 1:
        return
    expr = tree["children"][0]
    if expr.get("op") != "select_set" or len(expr.get("children", ())) != 2:
        return
    test, key = expr["children"]
    pc, op = expr["offset"], test["op"]
    if (
        test.get("offset") != pc
        or op not in OPERATIONS
        or len(test.get("children", ())) != 2
    ):
        return
    left, right = test["children"]
    x, y = factor(left, "x"), factor(right, "y")
    if not x or not y:
        return
    # The original conditional skips insertion. The return expression must be
    # its inverse, at the very same offset and with the same scale factors.
    skips = [v for i, k, v in report["facts"][entry] if i == pc and k == "scaled_skip"]
    expected = f"abs_x*{x}:{SKIP[op]}:y*{y}:"
    if len(skips) != 1 or not skips[0].startswith(expected):
        return
    source = [
        r
        for r in report.get("operand_sources", [])
        if r["method"] == entry and r["offset"] == pc
    ]
    if len(source) != 1 or "throw_if_null_or_nonpositive" not in source[0]["y"]:
        return
    bound = {}
    for role in ("x", "y"):
        operand = source[0][role]
        matches = [
            v
            for v in metrics
            if v["method"] == entry
            and v["offset"] == pc
            and v["operand"] == role
            and all(v[k] == operand[k] for k in ("column", "key", "path"))
        ]
        if len(matches) != 1 or not set(operand["path"]) <= set(unit["site_ids"]):
            return
        bound[role] = matches[0]
    a, b = bound["x"], bound["y"]
    if (
        key.get("op") != "row_column"
        or key.get("value") != a["key"]
        or any(
            not a.get(k) or a[k] != b.get(k) for k in ("identity", "quantity", "unit")
        )
    ):
        return
    # Use twice the smallest integral equality pair. This leaves space on
    # either side even for a strict comparison. Products fit signed JVM long.
    g = gcd(x, y)
    equal, ref = 2 * y // g, 2 * x // g
    points = {0, equal - 1, equal, equal + 1, ref, ref + 1}
    cases = [
        dict(x=v, y=ref, selected=OPERATIONS[op](abs(v) * x, ref * y))
        for v in sorted(points | {-v for v in points})
    ]
    return dict(
        offset=pc,
        comparison=op,
        factors=[x, y],
        fields=[a["field"], b["field"]],
        unit=a["unit"],
        equality=[equal, ref],
        cases=cases,
        includes_equality=OPERATIONS[op](equal * x, ref * y),
        accepts_below_reference=any(
            t["selected"] and 0 < abs(t["x"]) < ref for t in cases
        ),
        executable=False,
    )


def fields(check):
    return [
        dict(pair[role], method=pair["method"], offset=pair["offset"])
        for pair in check["pairs"]
        for role in ("x", "y")
    ]


def receipt(item, report, unit, check):
    """Re-derive each point from the same formula and field revision before display."""
    proof = item["threshold_experiment"]
    plan = derive(report, unit, fields(check))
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
        and proof["schema"] == "akg.synthetic-threshold/1"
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
            set(trial) == {"point", "receipt", "selected", "jumped"}
            and re.fullmatch("[0-9a-f]{64}", trial["receipt"])
            and trial["point"] == digest(point)
            and trial["selected"] is point["selected"]
            and trial["jumped"] is (not point["selected"])
        ):
            return
    return dict(plan, revision=digest(proof))
