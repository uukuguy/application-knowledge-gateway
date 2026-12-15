"""Small, typed static observations. Never serialize javap output or arbitrary strings."""

import re

from . import columns

OPS = {
    "add": "add",
    "sub": "subtract",
    "mul": "multiply",
    "div": "divide",
    "rem": "remainder",
}
LIB = {
    "java/lang/Math.abs": "absolute",
    "java/util/Set.add": "set_insert",
    "java/util/Map.merge": "merge",
    "java/lang/String.isEmpty": "is_empty",
    "java/lang/Integer.valueOf": "parse_integer",
    "java/lang/Integer.parseInt": "parse_integer",
    "java/lang/Long.parseLong": "parse_long",
    "java/lang/String.split": "split",
}
INVERSE = {"lt": "ge", "le": "gt", "gt": "le", "ge": "lt", "eq": "ne", "ne": "eq"}
NUM = r"-?\d{1,20}(?:\.\d+)?(?:[eE][+-]?\d+)?"
KEY = r"[a-zA-Z_][\w.-]{0,63}"
RULES = {
    "operation": "|".join(
        set(OPS.values())
        | set(LIB.values())
        | {"field_read", "field_write", "array_read", "throw"}
    ),
    "constant": NUM,
    "operand": NUM,
    "jump": r"(?:eq|ne|lt|le|gt|ge|null|nonnull):\d{1,5}",
    "return_if": r"(?:eq|ne|lt|le|gt|ge):" + NUM,
    "catch": r"\d{1,5}:\d{1,5}:(?:number_format|other)",
    "string_argument": KEY,
    "scaled_skip": r"abs_x\*-?\d{1,20}:(?:lt|le|ge|gt|eq|ne):y\*-?\d{1,20}:\d{1,5}",
    "parse_fallback": r"index_\d+:index_\d+:number_format",
    "map_projection": r"\d{1,5}",
    "indexed_lookup": r"\d{1,5}(?::\d{1,5}){7}",
    "implements": r"[\w$/]+",
}


def validate(facts, methods, sites):
    if not isinstance(facts, dict) or not facts.keys() <= methods.keys():
        raise ValueError("unknown evidence owner")
    refs = {(s["caller"], s["offset"]): s["callee"] for s in sites}
    for method, rows in facts.items():
        if not isinstance(rows, list):
            raise ValueError("expected evidence list")
        for row in rows:
            if (
                not isinstance(row, list)
                or len(row) != 3
                or type(row[0]) is not int
                or not 0 <= row[0] <= 65535
                or row[1] not in RULES
                or not isinstance(row[2], str)
                or not re.fullmatch(RULES[row[1]], row[2])
            ):
                raise ValueError("invalid static observation")
            if row[1] == "map_projection" and (
                not method.endswith(":" + columns.MAP_DESC)
                or "static" not in methods[method]
                or refs.get((method, row[0])) != columns.PUT
            ):
                raise ValueError("invalid projection")
            if row[1] == "indexed_lookup":
                x, _, _, y, _, helper, lookup, fail = map(int, row[2].split(":"))
                if not (
                    y < helper < x < lookup < fail < row[0]
                    and all(
                        refs.get((method, i), "").endswith(":" + columns.LIST_DESC)
                        for i in (x, y)
                    )
                    and refs.get((method, helper), "").endswith(":" + columns.MAP_DESC)
                    and refs.get((method, lookup)) == columns.GET
                ):
                    raise ValueError("invalid lookup")
            if row[1] == "string_argument" and (method, row[0]) not in refs:
                raise ValueError("unbound argument")


def number(op, arg):
    if op.startswith("iconst_"):
        return op[7:].replace("m1", "-1")
    if op in ("bipush", "sipush"):
        return arg.strip()
    if op.startswith("ldc"):
        m = re.search(r"// (?:int|long|double|float) (" + NUM + r")[lfd]?$", arg)
        if m:
            return m[1]
    return None


def scaled_skip(sequence):
    """Recognize only the straight-line, long-valued abs(x)*a cmp int(y)*b shape."""
    if len(sequence) != 10:
        return None
    ops = [s[1] for s in sequence]
    if not (
        ops[0] == "invokestatic"
        and sequence[0][2].endswith("Method java/lang/Math.abs:(J)J")
        and ops[2] == "lmul"
        and re.fullmatch(r"aload(?:_[0-3])?", ops[3])
        and ops[4:6] == ["invokevirtual", "i2l"]
        and sequence[4][2].endswith("Method java/lang/Integer.intValue:()I")
        and ops[7:9] == ["lmul", "lcmp"]
        and ops[9][2:] in INVERSE
    ):
        return None
    a, b = (number(*sequence[i][1:]) for i in (1, 6))
    if a is not None and b is not None:
        return f"abs_x*{a}:{ops[9][2:]}:y*{b}:{sequence[9][2]}"


def parse_index(sequence):
    """Require the same local array and destination field in try and catch."""
    if len(sequence) != 5:
        return None
    base, index, access, parse, write = sequence
    if (
        not base[1].startswith("aload")
        or access[1] != "aaload"
        or parse[1] != "invokestatic"
        or not parse[2].endswith(
            "Method java/lang/Integer.valueOf:(Ljava/lang/String;)Ljava/lang/Integer;"
        )
        or write[1] != "putfield"
    ):
        return None
    value = number(*index[1:])
    if value and value.isdigit():
        return base[1:], write[2], value


def extract(block, keys):
    rows = []
    ins = [
        (int(i), op, arg.strip())
        for i, op, arg in re.findall(
            r"^\s*(\d+):\s+([a-z][a-z_0-9]*)([^\n]*)", block, re.M
        )
    ]
    straight = "Exception table:" not in block
    if straight and (projection := columns.projection(ins)):
        rows.append(projection)
    # An incoming jump can bypass the adjacent literal or part of an expression.
    joins = {
        int(arg)
        for _, op, arg in ins
        if op.startswith(("if", "goto")) and arg.isdigit()
    }
    for n, (pos, op, arg) in enumerate(ins):
        prev = ins[n - 1] if n else (None, "", "")
        value = None if pos in joins else number(prev[1], prev[2])
        if op.startswith("invoke"):
            m = re.search(r"// (?:InterfaceMethod|Method) ([^:]+):\(([^)]*)\)", arg)
            if m and m[1] in LIB:
                rows.append([pos, "operation", LIB[m[1]]])
            if (
                m
                and m[2].endswith("Ljava/lang/String;")
                and pos not in joins
                and prev[1] in ("ldc", "ldc_w")
            ):
                key = prev[2].partition("// String ")[2]
                if key in keys:
                    rows.append([pos, "string_argument", key])
        elif re.fullmatch("[ilfd](add|sub|mul|div|rem)", op):
            if value is not None:
                rows.append([prev[0], "operand", value])
            rows.append([pos, "operation", OPS[op[1:]]])
        elif op in ("getfield", "putfield", "aaload", "athrow"):
            rows.append(
                [
                    pos,
                    "operation",
                    {
                        "getfield": "field_read",
                        "putfield": "field_write",
                        "aaload": "array_read",
                        "athrow": "throw",
                    }[op],
                ]
            )
            if op == "aaload" and value is not None:
                rows.append([prev[0], "constant", value])
        elif op.startswith("if"):
            test = op.removeprefix("if").removeprefix("_icmp").removeprefix("_acmp")
            if test not in (*INVERSE, "null", "nonnull"):
                continue
            rows.append([pos, "jump", test + ":" + arg])
            if n >= 9 and not any(step[0] in joins for step in ins[n - 8 : n + 1]):
                expr = scaled_skip(ins[n - 9 : n + 1])
                if expr:
                    rows.append([pos, "scaled_skip", expr])
                    if straight and (binding := columns.lookup(ins, n)):
                        rows.append(binding)
            if not op.startswith("if_icmp") or value is None:
                continue
            rows.append([prev[0], "constant", value])
            # Only invert a branch if the fall-through returns true and the target false.
            tail = ins[n + 1 : n + 5]
            if (
                [i[1] for i in tail] == ["iconst_1", "goto", "iconst_0", "ireturn"]
                and int(arg) == tail[2][0]
                and int(tail[1][2]) == tail[3][0]
            ):
                rows.append([pos, "return_if", INVERSE[test] + ":" + value])
    locations = {i[0]: n for n, i in enumerate(ins)}
    for start, end, target, kind in re.findall(
        r"^\s*(\d+)\s+(\d+)\s+(\d+)\s+Class (\S+)", block, re.M
    ):
        category = (
            "number_format" if kind == "java/lang/NumberFormatException" else "other"
        )
        rows.append([int(target), "catch", f"{start}:{end}:{category}"])
        if category == "number_format" and all(
            int(k) in locations for k in (start, end, target)
        ):
            a, b, c = (locations[int(k)] for k in (start, end, target))
            if (
                b - a == 6
                and ins[a][1] == "aload_0"
                and ins[c][1].startswith("astore")
                and c + 1 < len(ins)
                and ins[c + 1][1] == "aload_0"
            ):
                primary = parse_index(ins[a + 1 : b])
                fallback = parse_index(ins[c + 2 : c + 7])
                if primary and fallback and primary[:2] == fallback[:2]:
                    rows.append(
                        [
                            int(target),
                            "parse_fallback",
                            f"index_{primary[2]}:index_{fallback[2]}:number_format",
                        ]
                    )
    return sorted(rows)
