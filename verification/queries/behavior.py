"""Bounded interpreters for the fixed, invented inventory fixture only."""

CASES = [(s, 2, day) for s in ("N", "S", "X") for day in (4, 5, 6, 9)]

# Invented fixture rows. No database queries or application dependencies.
TABLES = {
    "stock_plan": [
        dict(area_code=s, start_day=5, end_day=9, base_qty=first, alt_qty=second)
        for s, first, second in (("N", 100, 55), ("S", "", 72))
    ],
    "stock_obs": [
        dict(
            area_code=s,
            asof_day=day,
            batch_no=batch,
            stock_qty=10 * day + batch + (30 if s == "S" else 0),
        )
        for s in ("N", "S", "X")
        for day in (2, 4, 5, 6, 9)
        for batch in (2, 4, 5, 6, 9)
    ],
}


def query(row, args):
    if "gap" in row:
        raise ValueError("query path incomplete")

    def matches(record, p):
        a, b = record[p["column"]], args[p["parameter"]]
        return {
            "lt": a < b,
            "le": a <= b,
            "gt": a > b,
            "ge": a >= b,
            "eq": a == b,
            "ne": a != b,
        }[p["op"]]

    found = [
        r for r in TABLES[row["table"]] if all(matches(r, p) for p in row["predicates"])
    ]
    if not found:
        return None
    if len(found) != 1:
        raise ValueError("ambiguous test rows")
    return ",".join(str(found[0][k]) for k in row["columns"])


def replay(report, args, i):
    """Interpret a small return AST on fixture rows. Do not execute a recovered statement."""
    unit = report["units"][i]
    if unit["query_gaps"]:
        raise ValueError("incomplete binding")
    resolved = {tuple(q["path"]): query(q, args) for q in unit["query_paths"]}

    def visit(node, trail):
        def child(j):
            return visit(node["children"][j], trail)

        op = node["op"]
        if op == "call":
            if "unit" in node:
                target = report["units"][node["unit"]]["entry"]
                return visit(report["returns"][target]["root"], trail + (node["site"],))
            return resolved[trail + tuple(node["path"])]
        if op == "choose":
            return child(1) if child(0) else child(2)
        if op == "return_value":
            return child(0)
        if op == "literal":
            return node["value"]
        if op == "is_null":
            return child(0) is None
        if op == "is_empty":
            return child(0) == ""
        if op == "split" and node["children"][1]["op"] == "comma" and child(2) == -1:
            return child(0).split(",")
        if op == "array_index":
            return child(0)[child(1)]
        if op == "parse_int":
            return int(child(0))
        if op == "subtract":
            return child(0) - child(1)
        raise ValueError("unsupported fixture operation")

    return visit(report["returns"][unit["entry"]]["root"], ())


def outputs(report):
    return [
        (
            replay(report, (day, s), 0),
            replay(report, (day, n, s), 1),
            replay(report, (s, n, day), 2),
        )
        for s, n, day in CASES
    ]


def ir_value(definitions, entry, args, stack=()):
    """Evaluate the normalized IR on fixed fixture rows without reading the discovery report."""
    ir = definitions[entry]
    if entry in stack or ir["gaps"] or len(args) != len(ir["parameters"]):
        raise ValueError("incomplete fixture definition")
    reads = [c["value"] for c in ir["clauses"] if c["kind"] == "access"]
    (root,) = [c["value"] for c in ir["clauses"] if c["kind"] == "return"]

    def visit(node):
        def child(i):
            return visit(node["children"][i])

        op = node["op"]
        if op == "parameter":
            return args[node["value"]]
        if op == "call":
            target = node["callee"]
            if target in definitions:
                params = tuple(visit(c) for c in node["children"][1:])
                return ir_value(definitions, target, params, stack + (entry,))
            (read,) = [r for r in reads if r.get("route", [None])[0] == target]
            return query(read, args)
        if op == "literal":
            return node["value"]
        if op == "choose":
            return child(1 if child(0) else 2)
        if op == "return_value":
            return child(0)
        if op == "is_null":
            return child(0) is None
        if op == "is_empty":
            return child(0) == ""
        if op == "split" and node["children"][1]["op"] == "comma" and child(2) == -1:
            return child(0).split(",")
        if op == "array_index":
            index = child(1)
            if index < 0:
                raise ValueError("negative array index")
            return child(0)[index]
        if op == "parse_int":
            n = int(child(0))
            if not -(2**31) <= n < 2**31:
                raise ValueError("out-of-range fixture input")
            return n
        if op == "subtract":
            return (child(0) - child(1) + 2**31) % 2**32 - 2**31
        raise ValueError("unsupported fixture IR operation")

    return visit(root)


def ir_outputs(program):
    defs = {u["logic"]["entry"]: u["logic"] for u in program["units"]}
    a, b, c = sorted(defs)
    return [
        (
            ir_value(defs, a, (day, s)),
            ir_value(defs, b, (day, n, s)),
            ir_value(defs, c, (s, n, day)),
        )
        for s, n, day in CASES
    ]
