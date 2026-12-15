"""Join symbolic operands to observed call sites. Never join on method names."""

from copy import deepcopy
from .returns import walk, node as expression
from .columns import unique_paths, bind_reduction


def selected_return(method, item, facts, bindings):
    from workbench.expressions import expression as local_expression
    from .facts import INVERSE

    selection = item.pop("selection")
    test = selection["test"]
    matches = [b for b in bindings if b["method"] == method and b["offset"] == test]
    if len(matches) != 1:
        item.update(gap="unverified_projection", offset=test)
        return
    (raw,) = [v for i, k, v in facts[method] if i == test and k == "scaled_skip"]
    condition = local_expression("scaled_skip", raw)["children"][0]
    condition.update(op=INVERSE[condition["op"]], offset=test)
    inserted = expression("row_column", selection["insert"], value=selection["column"])
    collect = expression("select_set", test, condition, inserted)
    item.update(
        root=expression("return_value", selection["result"], collect), test=test
    )


def link(slices, sites, calls, units, anchors, facts, bindings):
    path = unique_paths(calls, anchors)
    targets = {(s["caller"], s["offset"]): s["callee"] for s in sites}
    active = {(s["caller"], s["offset"]): i for i, s in enumerate(calls)}
    entries = {u["entry"]: i for i, u in enumerate(units)}
    relevant = {m for u in units for m in u["logic_methods"]}
    result = {}
    reductions = []
    for method in sorted(relevant):
        result[method] = item = deepcopy(slices[method])
        if "selection" in item:
            selected_return(method, item, facts, bindings)
        if "fold" in item:
            fold = item.pop("fold")
            binding = bind_reduction(method, fold, targets, facts, path)
            if not binding:
                item.update(gap="unverified_projection", offset=fold["invoke"])
                continue
            reductions.append(binding)
            terms = [
                expression("unknown", fold["parse"], value="x"),
                expression("unknown", fold["unbox"], value="y"),
            ]
            if fold["get"] < fold["parse"]:
                terms.reverse()
            product = expression("multiply", fold["product"], *terms)
            update = expression("fold_" + fold["operator"], fold["update"], product)
            item.update(root=expression("return_value", fold["exit"], update))
        if "root" not in item:
            continue
        for node in walk(item["root"]):
            if node["op"] not in ("call", "static_call"):
                continue
            at = method, node["offset"]
            node["callee"] = target = targets[at]
            if at in active:
                node["site"] = active[at]
            if target in entries:
                node["unit"] = entries[target]
            elif "site" in node:
                node["path"] = path(*at)
    for unit in units:
        root = result.get(unit["entry"], {}).get("root")
        if not root:
            continue
        helpers = {
            (n["offset"], n["callee"])
            for n in walk(root)
            if "callee" in n
            and "site" not in n
            and n["callee"] in unit["logic_methods"]
            and n["callee"] != unit["entry"]
            and "root" in result[n["callee"]]
        }
        if helpers:
            unit["value_helpers"] = [
                dict(offset=i, method=m) for i, m in sorted(helpers)
            ]
    return result, reductions


def compact(node, label):
    """Prefix form for the model. Disambiguate candidate IDs, sites and offsets."""
    op = node["op"]
    if op == "literal":
        return int(node["value"])
    if op == "state_code":
        return [op, node["value"]]
    if op == "decimal":
        return [op, node["value"]]
    if op == "row_column":
        return ["row_column", node["value"]]
    if op == "unknown":
        return ["operand", node["value"]]
    if op == "parameter":
        return ["parameter", node["value"]]
    args = [compact(child, label) for child in node.get("children", [])]
    if "callee" in node:
        if op == "call":
            args = args[1:]  # The object receiver is not a positional parameter.
        if "site" in node:
            ref = dict(site=node["site"])
            if "unit" in node:
                ref["unit"] = node["unit"]
            elif node.get("path"):
                ref["bus_path"] = node["path"]
        else:
            ref = dict(method=label(node["callee"]), offset=node["offset"])
        return ["callback" if op == "callback" else "result", ref, *args]
    if op == "opaque_string":
        return [op, dict(offset=node["offset"])]
    if op == "return_value":
        return args[0]
    return [op, *args]


def model_slices(report, label):
    """Include the entry and helper computations; other units get their own turn."""
    expressions = report["returns"]
    entries = {u["entry"] for u in report["units"]}
    result = {}
    for unit in report["units"]:
        entry = unit["entry"]
        pending = [entry]
        visible = {}
        while pending:
            method = pending.pop()
            if method in visible or method not in expressions:
                continue
            item = expressions[method]
            if "gap" in item:
                visible[method] = item
                continue
            root = item["root"]
            visible[method] = dict(value=compact(root, label))
            for b in report.get("operand_sources", []):
                if (b.get("kind") == "integer_reduction" or "test" in item) and b[
                    "method"
                ] == method:
                    visible[method]["operands"] = {
                        k: dict(
                            column=b[k]["column"],
                            key=b[k]["key"],
                            bus_path=b[k]["path"],
                            access="row" if k == "x" else "map_by_row_key",
                        )
                        for k in ("x", "y")
                    }
            for term in walk(root):
                target = term.get("callee")
                if (
                    target in expressions
                    and target not in entries
                    and "site" not in term
                ):
                    pending.append(target)
        result[label(entry)] = {label(k): v for k, v in sorted(visible.items())}
    return result


def argument_paths(expressions, facts, calls):
    """Allow a builder key only when its result flows into this call's arguments."""
    routes = []
    for i, site in enumerate(calls):
        method = site["caller"]
        keys = {pos for pos, k, _ in facts.get(method, []) if k == "string_argument"}
        matched = keys.intersection([site["offset"]])
        root = expressions.get(method, {}).get("root")
        if keys and root:
            for node in walk(root):
                if node.get("site") == i:
                    args = node.get("children", [])[int(node["op"] == "call") :]
                    for arg in args:
                        matched.update(
                            child["offset"]
                            for child in walk(arg)
                            if child["op"] in ("call", "static_call")
                            and child["offset"] in keys
                        )
        routes.append(sorted(matched))
    return routes
