"""Static business proposals. No fixture, row dictionary, runtime trial or answer key."""

import re

from akg.knowledge import digest
from analyzer.logic import derive
from verification.national.site_directory import inputs
from .akg_scaled_predicate import compare_magnitude


def parts(node, op, count):
    if node.get("op") != op or len(node.get("children", [])) != count:
        raise ValueError("unsupported expression")
    return node["children"]


def scale(node):
    if node["op"] != "literal" or not re.fullmatch("[1-9][0-9]{0,5}", node["value"]):
        raise ValueError("unsupported scale")
    return int(node["value"])


def compile_selection(ir, sources, reads, index):
    """A deliberately narrow backend for a two-source guarded set projection."""
    if ir["parameters"] or ir["result"] != "Ljava/util/Set;":
        return None
    try:
        (source,) = [s for s in sources if s["method"] == ir["entry"]]
        (ret,) = [c["value"] for c in ir["clauses"] if c["kind"] == "return"]
        (select,) = parts(ret, "return_value", 1)
        comparison, projection = parts(select, "select_set", 2)
        relation = comparison["op"]
        if relation not in ("ge", "gt", "le", "lt"):
            return None
        left, right = parts(comparison, relation, 2)
        magnitude, a = parts(left, "mul", 2)
        (x,) = parts(magnitude, "abs", 1)
        y, b = parts(right, "mul", 2)
        if (x, y) != (dict(op="unknown", value="x"), dict(op="unknown", value="y")):
            return None
        operands = [c["value"] for c in ir["clauses"] if c["kind"] == "operand"]
        if len(operands) != 2 or "throw_if_null_or_nonpositive" not in source["y"]:
            return None
        plan = dict(a=scale(a), b=scale(b), relation=relation)
        for side in ("x", "y"):
            (operand,) = [v for v in operands if v["operand"] == side]
            path = source[side]
            (read,) = [
                r for r in reads if r["id"] in path["path"] and index in r["consumers"]
            ]
            if operand["guarded"] != (side == "y") or any(
                operand[k] != path[k] or type(path[k]) is not int or path[k] < 0
                for k in ("key", "column")
            ):
                return None
            plan[side] = dict(batch=read["key"], key=path["key"], column=path["column"])
        if plan["x"]["batch"] == plan["y"]["batch"] or projection != dict(
            op="row_column", value=plan["x"]["key"]
        ):
            return None
        return plan
    except (KeyError, TypeError, ValueError):
        return None


def propose(report, package, audit):
    units = derive(report, package, report["package_sha256"])["units"]
    reads = inputs(report)["items"]
    reviews = audit["response"]["items"]
    if sorted(r["id"] for r in reviews) != list(range(len(units))):
        raise ValueError("ambiguous review alignment")
    drafts = []
    for i, unit in enumerate(units):
        ir = unit["logic"]
        (review,) = [r for r in reviews if r["id"] == i]
        plan = None
        if review["role"] == "unit":
            plan = compile_selection(ir, report["operand_sources"], reads, i)
        drafts.append(
            dict(
                entry=ir["entry"],
                logic=digest(ir),
                review=review,
                parameters=ir["parameters"],
                result=ir["result"],
                preview=plan,
                production_authorized=False,
            )
        )
    return dict(
        report=digest(report), audit=digest(audit), model=audit["model"], drafts=drafts
    )


def execute(plan, batches):
    """Only the synthetic adapter supplies rows. Fail closed outside its domain."""

    def pairs(side):
        spec = plan[side]
        for row in batches[spec["batch"]]:
            identifier, raw = row[spec["key"]], row[spec["column"]]
            if not identifier or not re.fullmatch("-?[0-9]+", raw):
                raise ValueError("invalid row")
            yield identifier, int(raw)

    refs = {}
    for identifier, value in pairs("y"):
        if identifier in refs or not -(2**31) <= value < 2**31:
            raise ValueError("ambiguous or invalid reference")
        refs[identifier] = value
    return sorted(
        {
            identifier
            for identifier, value in pairs("x")
            if compare_magnitude(
                value, refs.get(identifier), plan["a"], plan["relation"], plan["b"]
            )
        }
    )
