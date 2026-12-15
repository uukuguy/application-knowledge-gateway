"""Compile a bounded data-only plan from revision-bound static evidence."""

from .recovery import structure
from .scan import view_for


def require(ok):
    if not ok:
        raise ValueError("unsupported shape")


def compile_plan(report, revision, entry, operator=None):
    units = {u["entry"]: u for u in report["units"]}
    sources = {}
    examples = {}
    included = []
    budget = 512

    def source(method, kind):
        require(sources.get(method, kind) == kind)
        sources[method] = kind
        return method

    def pair(method, root):
        (s,) = [row for row in report["operand_sources"] if row["method"] == method]

        def operand(side):
            p = s[side]
            c = report["calls"][p["path"][0]]
            require(
                c["caller"] == method
                and 0 <= p["key"] < 64
                and 0 <= p["column"] < 64
                and p["key"] != p["column"]
            )
            key = source(c["callee"], "rows")
            return dict(source=key, key=p["key"], column=p["column"])

        x, y = operand("x"), operand("y")
        require(x["source"] != y["source"])
        if root["op"] == "fold_add":
            require(
                s.get("kind") == "integer_reduction"
                and s.get("operator") == "add"
                and "unbox" in s["y"]
            )
            require(
                root
                == dict(
                    op="fold_add",
                    children=[
                        dict(
                            op="multiply",
                            children=[dict(op="unknown", value=v) for v in ("y", "x")],
                        )
                    ],
                )
            )
            return ["sum", x, y]
        require("throw_if_null_or_nonpositive" in s["y"])
        cond, out = root["children"]
        left, right = cond["children"]
        a, b = left["children"][1]["value"], right["children"][1]["value"]
        require(cond["op"] == "ge" and out == dict(op="row_column", value=x["key"]))
        for branch, term, factor in [
            (left, dict(op="abs", children=[dict(op="unknown", value="x")]), a),
            (right, dict(op="unknown", value="y"), b),
        ]:
            require(
                branch
                == dict(op="mul", children=[term, dict(op="literal", value=factor)])
                and str(int(factor)) == factor
                and 0 < int(factor) <= 999999
            )
        return ["select", x, y, int(a), int(b)]

    def compile_unit(method):
        require(
            method in units
            and ":()" in method
            and method not in included
            and len(included) < 16
        )
        included.append(method)
        view = view_for(report, units[method], revision, {}, dict(evidence=[]))
        trees = view["trees"]
        (tree,) = [t for t in trees if t["role"] == "entry" and t["method"] == method]
        root = structure(tree["root"])

        def expr(n, arity=0):
            nonlocal budget
            budget -= 1
            require(budget > 0)
            op = n["op"]
            cs = n.get("children", [])
            value = n.get("value")
            if op == "return_value" and len(cs) == 1:
                return expr(cs[0], arity)
            if op in ("select_set", "fold_add"):
                return pair(method, n)
            if op == "call":
                callee = n["callee"]
                if callee in units:
                    require(cs == [dict(op="this")])
                    return compile_unit(callee)
                require(
                    callee.endswith(":()Ljava/lang/String;")
                    and cs == [dict(op="field", children=[dict(op="this")])]
                )
                return ["read", source(callee, "text")]
            if op == "static_call":
                (t,) = [
                    t
                    for t in trees
                    if t["method"] == n["callee"] and t["role"] == "helper"
                ]
                return [
                    "invoke",
                    expr(structure(t["root"]), len(cs)),
                    *[expr(c, arity) for c in cs],
                ]
            if op == "split" and cs[1:] == [
                dict(op="comma"),
                dict(op="literal", value=-1),
            ]:
                return ["split", expr(cs[0], arity)]
            if op == "parameter" and type(value) is int and 0 <= value < arity:
                return ["arg", value]
            if op == "literal" and type(value) is int:
                return ["literal", value]
            if op == "state_code" and type(value) is int and n.get("book"):
                return ["code", value]
            if op == "array_index":
                require(cs[1]["op"] == "literal" and 0 <= cs[1]["value"] < 32)
            names = {
                "choose": ("if", 3),
                "array_index": ("index", 2),
                "parse_int": ("int", 1),
                "is_empty": ("empty", 1),
                "abs": ("abs", 1),
                **{k: (k, 2) for k in ("add", "subtract", "gt", "lt", "eq")},
            }
            name, count = names[op]
            require(len(cs) == count)
            return [name, *[expr(c, arity) for c in cs]]

        if method == entry and operator and operator != method:
            require(
                root["op"] == "return_value"
                and root["children"][0].get("callee") == operator
            )
        return expr(root)

    expression = compile_unit(entry)
    result = entry.split(")")[-1]
    shape = {
        "I": "integer",
        "Ljava/util/Set;": "array",
        "Ljava/lang/String;": "object",
    }[result]
    for key, kind in sources.items():
        examples[key] = "12,3,2" if kind == "text" else [["A", 2, 90], ["B", 1, 30]]

    def sample(e):
        if e[0] in ("sum", "select"):
            for spec in e[1:3]:
                for row in examples[spec["source"]]:
                    row.extend([1] * (max(spec["key"], spec["column"]) + 1 - len(row)))
            if e[0] == "select":
                for row in examples[e[2]["source"]]:
                    row[e[2]["column"]] = 100
        for child in e[1:]:
            if isinstance(child, list):
                sample(child)

    sample(expression)
    return dict(
        expression=expression, sources=sources, units=included, shape=shape
    ), examples
