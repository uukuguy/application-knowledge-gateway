"""Standalone preview runtime. Only data and a closed set of operations are accepted."""

import re


def integer(v):
    if isinstance(v, str) and re.fullmatch(r"-?[0-9]{1,10}", v):
        v = int(v)
    if type(v) is not int or not -(2**31) < v < 2**31:
        raise ValueError("integer outside preview domain")
    return v


def run(plan, batch):
    if not isinstance(batch, dict) or set(batch) != set(plan["sources"]):
        raise ValueError("source mismatch")
    for name, kind in plan["sources"].items():
        v = batch[name]
        if kind == "text":
            if not isinstance(v, str) or len(v) > 1024:
                raise ValueError("invalid text")
        elif (
            not isinstance(v, list)
            or len(v) > 500
            or any(
                not isinstance(row, list)
                or len(row) > 64
                or any(type(cell) not in (int, str) for cell in row)
                for row in v
            )
        ):
            raise ValueError("invalid rows")

    def rows(spec):
        for row in batch[spec["source"]]:
            key = row[spec["key"]]
            if not isinstance(key, str) or not key or len(key) > 128:
                raise ValueError("missing identifier")
            yield key, integer(row[spec["column"]])

    def compute(expr, args=()):
        op, *parts = expr
        if op == "read":
            return batch[parts[0]]
        if op == "arg":
            return args[parts[0]]
        if op == "literal":
            return parts[0]
        if op == "code":
            return {"code_index": parts[0], "labels_confirmed": False}
        if op == "if":
            return compute(parts[1] if compute(parts[0], args) else parts[2], args)
        if op == "invoke":
            return compute(parts[0], [compute(p, args) for p in parts[1:]])
        if op in ("select", "sum"):
            x, y = parts[:2]
            refs = {}
            for key, v in rows(y):
                if key in refs:
                    raise ValueError("ambiguous reference")
                refs[key] = v
            selected = set()
            total = 0
            for key, v in rows(x):
                ref = refs[key]
                if op == "select":
                    if ref <= 0:
                        raise ValueError("nonpositive reference")
                    if abs(v) * parts[2] >= ref * parts[3]:
                        selected.add(key)
                else:
                    total = integer(total + integer(v * ref))
            return sorted(selected) if op == "select" else total
        vals = [compute(p, args) for p in parts]
        a = vals[0]
        if op == "split":
            return a.split(",")
        if op == "empty":
            return len(a) == 0
        if op == "int":
            return integer(a)
        if op == "abs":
            return abs(integer(a))
        b = vals[1]
        if op == "index":
            return a[b]
        if op == "add":
            return integer(a + b)
        if op == "subtract":
            return integer(a - b)
        if op == "lt":
            return a < b
        if op == "gt":
            return a > b
        if op == "eq":
            return a == b
        raise ValueError("unsupported operation")

    return compute(plan["expression"])
