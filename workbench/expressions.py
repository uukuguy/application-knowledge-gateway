"""Partial expression ASTs derived solely from typed JVM observations."""

import re

from .formula import formula

SCHEMA = "akg.expression/1"
COMPARE = r"(lt|le|eq|ne|gt|ge)"
NUMBER = r"(-?\d{1,20}(?:\.\d+)?(?:[eE][+-]?\d+)?)"


def node(op, *children, value=None):
    return {
        "op": op,
        **({"value": value} if value is not None else {}),
        **({"children": list(children)} if children else {}),
    }


def expression(kind, value):
    if kind == "scaled_skip":
        match = re.fullmatch(
            r"abs_x\*(-?\d{1,20}):" + COMPARE + r":y\*(-?\d{1,20}):(\d{1,5})", value
        )
        if match:
            a, comparison, b, target = match.groups()
            left = node(
                "mul", node("abs", node("unknown", value="x")), node("literal", value=a)
            )
            right = node("mul", node("unknown", value="y"), node("literal", value=b))
            return node("jump_if", node(comparison, left, right), value=target)
    if kind == "return_if":
        match = re.fullmatch(COMPARE + ":" + NUMBER, value)
        if match:
            comparison, number = match.groups()
            return node(
                "return_bool",
                node(
                    comparison,
                    node("unknown", value="x"),
                    node("literal", value=number),
                ),
            )
    if kind == "parse_fallback":
        match = re.fullmatch(r"index_(\d+):index_(\d+):number_format", value)
        if match:
            return node(
                "on_number_format",
                *(
                    node("parse_int", node("array_index", value=i))
                    for i in match.groups()
                ),
            )


def trees(rows):
    return [
        dict(offset=offset, kind=kind, root=root)
        for offset, kind, value in rows
        if (root := expression(kind, value))
    ]


def attach_sources(tree, method, bindings, sites):
    if tree["kind"] not in ("scaled_skip", "return_expression"):
        return
    matches = [
        b for b in bindings if b["method"] == method and b["offset"] == tree["offset"]
    ]
    if len(matches) != 1:
        return
    sources = {}
    for key in ("x", "y"):
        source = matches[0][key]
        path = source["path"]
        sources[key] = dict(source, path=path if set(path) <= sites else [])
    tree["sources"] = sources


def visible_return(node, site_ids, hints, metrics, attributes=(), codes=()):
    data = dict(node)
    data.pop("code_label", None)
    if node["op"] == "state_code" and codes:
        from akg.knowledge import digest

        i = node["value"]
        if node.get("book") == digest(codes) and type(i) is int and 0 <= i < len(codes):
            data["code_label"] = codes[i]
    if "children" in node:
        data["children"] = [
            visible_return(c, site_ids, hints, metrics, attributes, codes)
            for c in node["children"]
        ]
    array = node["op"] == "array_index" and node["children"][0]["op"] == "parameter"
    if node["op"] == "row_column" or array:
        col = node["children"][1].get("value") if array else node["value"]
        fields = [
            a
            for a in attributes
            if a["offset"] == node.get("offset")
            and a["column"] == col
            and set(a["path"]) <= site_ids
        ]
        if fields:
            data["attributes"] = fields
        numbers = [
            m
            for m in metrics
            if m["operand"] == "pipeline"
            and m["offset"] == node["offset"]
            and m["column"] == col
            and set(m["path"]) <= site_ids
        ]
        if len(numbers) == 1:
            data["metric"] = numbers[0]
    if "path" in node:
        path = node["path"]
        data["path"] = path if set(path) <= site_ids else []
        data["objects"] = sorted(
            {h["label"] for h in hints if set(h["sites"]).intersection(data["path"])}
        )
    if node["op"] in ("array_index", "call", "static_call"):
        matching = [
            m
            for m in metrics
            if m["offset"] == node["offset"] and m["operand"] == "scalar"
        ]
        if len(matching) == 1:
            metric = matching[0]
            source = node
            if node["op"] == "array_index":
                array, i = node["children"]
                if array["op"] != "split" or i.get("value") != metric["column"]:
                    return data
                source = array["children"][0]
            if (
                metric["path"]
                and source.get("path") == metric["path"]
                and set(metric["path"]) <= site_ids
            ):
                data["metric"] = metric
    return data


def state_arguments(trees, decisions):
    targets = {d["method"] for d in decisions if d["role"] == "helper"}
    for tree in trees:
        if tree["role"] != "entry" or tree["kind"] != "return_expression":
            continue
        stack = [tree["root"]]
        while stack:
            call = stack.pop()
            stack.extend(call.get("children", ()))
            if call.get("callee") not in targets or call["op"] != "static_call":
                continue
            for index, term in enumerate(call.get("children", ())):
                todo = [term]
                sources = set()
                while todo:
                    item = todo.pop()
                    todo.extend(item.get("children", ()))
                    if "unit" in item and "site" in item:
                        sources.add((item["unit"], item["site"]))
                yield dict(
                    call=call["offset"],
                    parameter=index,
                    formula=formula(dict(root=term)),
                    sources=[dict(candidate=c, site=i) for c, i in sorted(sources)],
                )


def state_decisions(report, trees):
    """List code positions only in this entry and its returned helper, counting shared leaves once."""
    if "states" not in report:
        return
    decisions = []
    for tree in trees:
        if tree["kind"] != "return_expression" or tree["role"] not in {
            "entry",
            "helper",
        }:
            continue
        root = tree["root"]
        mapped = (
            root["op"] == "return_value" and root["children"][0]["op"] == "set_sorted"
        )
        if not mapped and not (
            root["op"] == "choose" and tree["method"].endswith(")Ljava/lang/String;")
        ):
            continue
        tokens = {}
        todo = [root]
        while todo:
            term = todo.pop()
            todo.extend(term.get("children", ()))
            if term["op"] in {"state_code", "opaque_string"}:
                tokens[term["offset"]] = dict(
                    offset=term["offset"],
                    index=term.get("value"),
                    label=term.get("code_label"),
                )
        if tokens:
            decisions.append(
                dict(
                    method=tree["method"],
                    role=tree["role"],
                    kind="map" if mapped else "return",
                    codes=[tokens[i] for i in sorted(tokens)],
                )
            )
    if decisions:
        return dict(
            book=report["states"]["book"]["revision"],
            arguments=list(state_arguments(trees, decisions)),
            decisions=decisions,
            complete=all(c["label"] is not None for d in decisions for c in d["codes"]),
        )


def unit_view(report, unit, revision, hints=(), metrics=(), attributes=(), codes=()):
    facts = report.get("facts", {})
    possible = {
        m for group in unit.get("possible_implementations", {}).values() for m in group
    }
    methods = set(unit.get("evidence_methods", [])) | possible
    logic = set(unit.get("logic_methods", []))
    helpers = {h["method"] for h in unit.get("value_helpers", [])}
    methods.update(logic)
    entries = {u["entry"] for u in report.get("units", [])}
    roots = []
    gaps = []
    for method in sorted(
        methods, key=lambda m: (m != unit["entry"], m not in helpers, m)
    ):
        role = (
            "entry"
            if method == unit["entry"]
            else "helper"
            if method in helpers
            else "possible"
            if method in possible
            else "downstream"
        )
        local_trees = []
        selected = None
        if method in logic:
            item = report["returns"][method]
            if "gap" in item:
                gaps.append(dict(method=method, role=role, **item))
            else:
                root = item["root"]
                selected = item.get("test")
                # Omit trivial pass-through accessors, retaining them in the report.
                if (
                    method in entries
                    or method in helpers
                    or root["op"] == "choose"
                    or root["children"][0]["op"]
                    not in ("call", "static_call", "cast", "field", "parameter", "this")
                ):
                    local_trees.append(
                        dict(
                            kind="return_expression",
                            offset=selected if selected is not None else root["offset"],
                            root=visible_return(
                                root,
                                set(unit["site_ids"]),
                                hints,
                                [m for m in metrics if m["method"] == method],
                                [a for a in attributes if a["method"] == method],
                                codes,
                            ),
                        )
                    )
        for tree in [*local_trees, *trees(facts.get(method, []))]:
            if tree["kind"] == "scaled_skip" and tree["offset"] == selected:
                continue
            attach_sources(
                tree, method, report.get("operand_sources", []), set(unit["site_ids"])
            )
            for variable, source in tree.get("sources", {}).items():
                method_index = unit["evidence_methods"].index(method)
                source["review_id"] = (
                    f"{revision}:{method_index}@{tree['offset']}:{variable}"
                )
                for m in metrics:
                    if (
                        m["method"] == method
                        and m["offset"] == tree["offset"]
                        and m["operand"] == variable
                        and all(m[k] == source[k] for k in ("path", "column", "key"))
                    ):
                        source["metric"] = m
                source["calls"] = [report["calls"][i] for i in source["path"]]
                source["catalog"] = [
                    h for h in hints if set(h["sites"]).intersection(source["path"])
                ]
            roots.append(dict(method=method, role=role, formula=formula(tree), **tree))
    decisions = state_decisions(report, roots)
    return dict(
        schema=SCHEMA,
        **({"state_decisions": decisions} if decisions else {}),
        report=revision,
        entry=unit["entry"],
        methods=len(methods),
        has_facts="facts" in report,
        trees=roots,
        **({"gaps": gaps} if logic else {}),
    )
