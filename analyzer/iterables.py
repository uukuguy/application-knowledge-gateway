"""Bounded List<String[]> filters and multi-source set assembly. No class loading."""

import re

from .columns import LOOP, SET_ADD, ITERATOR, HAS_NEXT, NEXT, match
from .facts import INVERSE
from .returns import node, parameters

STRING = "Ljava/lang/String;"
LIST = "Ljava/util/List;"
SET = "Ljava/util/Set;"
EQUALS = "java/lang/String.equals:(Ljava/lang/Object;)Z"
PARSE = "java/lang/Integer.parseInt:(Ljava/lang/String;)I"
CONTAINS = "java/util/Set.contains:(Ljava/lang/Object;)Z"
ARRAYS = "java/util/Arrays.asList:([Ljava/lang/Object;)Ljava/util/List;"
KEYS = "select_keys"
MERGE = "merge_keys"
MAX_TERMS = 12
MAX_SOURCES = 8


def require(test):
    if not test:
        raise ValueError("invalid collection evidence")


def signature(method, filter_method):
    args = parameters(method)
    prefix = [LIST] if filter_method else []
    n = len(prefix)
    return (
        method.endswith(")" + SET)
        and args[:n] == prefix
        and 1 <= len(args) - n <= 8
        and all(t in ("I", STRING) for t in args[n:])
    )


def distinct(bindings, names, first):
    values = [int(bindings[name]) for name in names]
    return min(values) >= first and len(set(values)) == len(values)


def term(ins, row, skip, args):
    if len(ins) != 6 or ins[-1][2] != skip:
        return
    at, jump, _ = ins[-1]
    col = ["aload " + row, "index $column", "read|aaload"]
    if jump in ("ifeq", "ifne"):
        fmt = "text"
        template = [*col, "aload $param", "cast|invokevirtual " + EQUALS]
    elif jump.startswith("if_icmp") and jump[7:] in INVERSE:
        value = [*col, "cast|invokestatic " + PARSE]
        first = ins[0][1].startswith("iload")
        fmt = "number_right" if first else "number_left"
        template = ["iload $param", *value] if first else [*value, "iload $param"]
    else:
        return
    found = match(ins[:-1], template)
    if not found:
        return
    param = int(found["param"])
    expected = STRING if fmt == "text" else "I"
    if (
        not 0 < param < len(args)
        or args[param] != expected
        or int(found["column"]) > 255
    ):
        return
    return dict(
        mode=fmt,
        test=at,
        **{k: int(found[k]) for k in ("column", "param", "read", "cast")},
    )


def filter_pattern(ins, method):
    if (
        not signature(method, True)
        or len(ins) < 29
        or (len(ins) - 23) % 6
        or (len(ins) - 23) // 6 > MAX_TERMS
    ):
        return
    head = match(
        ins[:14],
        [
            "new java/util/HashSet",
            "dup",
            'invokespecial java/util/HashSet."<init>":()V',
            "astore $output",
            "aload 0",
            *LOOP,
        ],
    )
    if not head or not distinct(
        head, ("output", "iterator", "row"), len(parameters(method))
    ):
        return
    tail = match(
        ins[-9:],
        [
            "aload " + head["output"],
            "aload " + head["row"],
            "index $key",
            "read|aaload",
            "insert|invokeinterface " + SET_ADD,
            "pop",
            "skip|goto " + head["loop"],
            "exit|aload " + head["output"],
            "result|areturn",
        ],
    )
    if not tail or head["end"] != tail["exit"] or int(tail["key"]) > 255:
        return
    tests = [
        term(ins[i : i + 6], head["row"], tail["skip"], parameters(method))
        for i in range(14, len(ins) - 9, 6)
    ]
    if all(tests):
        return dict(kind=KEYS, tests=tests, **{k: int(v) for k, v in tail.items()})


def merge_pattern(ins, method, refs):
    if not signature(method, False) or len(ins) < 45:
        return
    args = parameters(method)
    count = len(args)
    select = 3 + count
    if select >= len(ins) or ins[select][1] != "invokestatic":
        return
    helper = refs.get(ins[select][0], "")
    if not helper or not signature(helper, True):
        return
    required = parameters(helper)[1:]
    if len(required) != count:
        return
    arguments = [
        ("iload" if t == "I" else "aload") + f" $arg{i}" for i, t in enumerate(required)
    ]
    start = select + 8
    prefix = match(
        ins[:start],
        [
            "aload 0",
            "getfield",
            "source|invokevirtual :()" + LIST,
            *arguments,
            "helper|invokestatic",
            "astore $valid",
            "new java/util/TreeSet",
            "dup",
            'invokespecial java/util/TreeSet."<init>":()V',
            "astore $output",
            "index $count",
            "anewarray",
        ],
    )
    if not prefix or not ins[start - 1][2].endswith("// class java/util/List"):
        return
    positions = [int(prefix[f"arg{i}"]) - 1 for i in range(count)]
    if any(
        j < 0 or j >= count or args[j] != t
        for j, t in zip(positions, required, strict=True)
    ):
        return
    size = int(prefix["count"])
    if not 1 <= size <= MAX_SOURCES:
        return
    sources = []
    for i in range(size):
        bind = match(
            ins[start : start + 6],
            [
                "dup",
                "index " + str(i),
                "aload 0",
                "getfield",
                "call|invokevirtual :()" + LIST,
                "aastore",
            ],
        )
        if not bind:
            return
        sources.append(int(bind["call"]))
        start += 6
    tail_ins = ins[start:]
    if len(tail_ins) < 12 or tail_ins[-11][1] not in ("ifeq", "ifne"):
        return
    tail = match(
        tail_ins,
        [
            "invokestatic " + ARRAYS,
            "invokeinterface " + ITERATOR,
            "astore $outer",
            "top|aload $outer",
            "invokeinterface " + HAS_NEXT,
            "ifeq $exit",
            "aload $outer",
            "invokeinterface " + NEXT,
            "checkcast java/util/List",
            "astore $rows",
            "aload $rows",
            *LOOP,
            "aload " + prefix["valid"],
            "aload $row",
            "index $key",
            "read|aaload",
            "contains|invokeinterface " + CONTAINS,
            "test|" + tail_ins[-11][1] + " $skip",
            "aload " + prefix["output"],
            "aload $row",
            "index $column",
            "project|aaload",
            "insert|invokeinterface " + SET_ADD,
            "pop",
            "step|goto $back",
            "next|goto $again",
            "done|aload " + prefix["output"],
            "result|areturn",
        ],
    )
    if not tail or any(
        tail[k] != tail[v]
        for k, v in (
            ("exit", "done"),
            ("end", "next"),
            ("step", "skip"),
            ("loop", "back"),
            ("top", "again"),
        )
    ):
        return
    if not distinct(
        {**prefix, **tail},
        ("output", "valid", "outer", "rows", "iterator", "row"),
        count + 1,
    ):
        return
    if max(int(tail["key"]), int(tail["column"])) > 255:
        return
    return dict(
        kind=MERGE,
        source=int(prefix["source"]),
        helper=int(prefix["helper"]),
        arguments=positions,
        sources=sources,
        **{
            k: int(tail[k])
            for k in (
                "key",
                "read",
                "contains",
                "test",
                "column",
                "project",
                "insert",
                "step",
                "result",
            )
        },
    )


def extract(block, method, static, refs):
    if "Exception table:" in block or not method.endswith(")" + SET):
        return
    ins = [
        (int(i), op, arg.strip())
        for i, op, arg in re.findall(
            r"^\s*(\d+):\s+([a-z][a-z_0-9]*)([^\n]*)", block, re.M
        )
    ]
    if (
        len(ins) > 256
        or not ins
        or ins[0][0]
        or sorted({i for i, _, _ in ins}) != [i for i, _, _ in ins]
    ):
        return
    return filter_pattern(ins, method) if static else merge_pattern(ins, method, refs)


def column(rows, at, index):
    require(type(index) is int and 0 <= index <= 255)
    require([at, "operation", "array_read"] in rows)
    require(
        any(
            k == "constant" and v == str(index) and 1 <= at - i <= 3 for i, k, v in rows
        )
    )


def jump(rows, at, target):
    values = [v for i, k, v in rows if i == at and k == "jump"]
    require(len(values) == 1)
    op, offset = values[0].split(":")
    require(op in INVERSE and int(offset) == target)
    return op


def ordered(*offsets):
    require(all(type(i) is int and 0 <= i <= 65535 for i in offsets))
    require(list(offsets) == sorted(set(offsets)))


def validate(data, methods, sites, facts, slices):
    """Check all claimed calls, numeric column indices and branch targets on receipt."""
    require(isinstance(data, dict))
    refs = {(s["caller"], s["offset"]): s["callee"] for s in sites}
    for method, item in data.items():
        require(
            isinstance(item, dict)
            and method in methods
            and "gap" in slices.get(method, {})
        )
        rows = facts.get(method, [])
        args = parameters(method)
        kind = item.get("kind")
        require(
            signature(method, kind == KEYS)
            and ("static" in methods[method]) == (kind == KEYS)
        )
        require(refs.get((method, item["insert"])) == SET_ADD)
        require([item["insert"], "operation", "set_insert"] in rows)
        if kind == KEYS:
            require(
                set(item)
                == {"kind", "tests", "key", "read", "insert", "skip", "exit", "result"}
            )
            require(
                isinstance(item["tests"], list) and 1 <= len(item["tests"]) <= MAX_TERMS
            )
            tail = 0
            for condition in item["tests"]:
                require(
                    isinstance(condition, dict)
                    and set(condition)
                    == {"mode", "column", "param", "read", "cast", "test"}
                )
                mode = condition["mode"]
                require(mode in ("text", "number_left", "number_right"))
                p = condition["param"]
                require(
                    type(p) is int
                    and 0 < p < len(args)
                    and args[p] == (STRING if mode == "text" else "I")
                )
                ordered(tail, condition["read"], condition["cast"], condition["test"])
                column(rows, condition["read"], condition["column"])
                require(
                    refs.get((method, condition["cast"]))
                    == (EQUALS if mode == "text" else PARSE)
                )
                op = jump(rows, condition["test"], item["skip"])
                require(mode != "text" or op in ("eq", "ne"))
                tail = condition["test"]
            ordered(
                tail,
                item["read"],
                item["insert"],
                item["skip"],
                item["exit"],
                item["result"],
            )
            column(rows, item["read"], item["key"])
            require(sum(r[1] == "jump" for r in rows) == len(item["tests"]) + 1)
        elif kind == MERGE:
            require(
                set(item)
                == {
                    "kind",
                    "source",
                    "helper",
                    "arguments",
                    "sources",
                    "key",
                    "read",
                    "contains",
                    "test",
                    "column",
                    "project",
                    "insert",
                    "step",
                    "result",
                }
            )
            require(
                isinstance(item["sources"], list)
                and 1 <= len(item["sources"]) <= MAX_SOURCES
            )
            ordered(
                item["source"],
                item["helper"],
                *item["sources"],
                item["read"],
                item["contains"],
                item["test"],
                item["project"],
                item["insert"],
                item["step"],
                item["result"],
            )
            for at in [item["source"], *item["sources"]]:
                require(refs.get((method, at), "").endswith(":()" + LIST))
            target = refs.get((method, item["helper"]))
            require(target and signature(target, True))
            expected = parameters(target)[1:]
            require(
                isinstance(item["arguments"], list)
                and len(expected) == len(item["arguments"]) == len(args)
            )
            require(
                all(
                    type(j) is int and 0 <= j < len(args) and args[j] == t
                    for j, t in zip(item["arguments"], expected, strict=True)
                )
            )
            require(refs.get((method, item["contains"])) == CONTAINS)
            require(jump(rows, item["test"], item["step"]) in ("eq", "ne"))
            column(rows, item["read"], item["key"])
            column(rows, item["project"], item["column"])
            require(sum(r[1] == "jump" for r in rows) == 3)
        else:
            require(False)


def selected(item, rows):
    conditions = []
    for term in item["tests"]:
        mode = term["mode"]
        row = node("row_column", term["read"], value=term["column"])
        param = node("parameter", 0, value=term["param"])
        skipped = jump(rows, term["test"], item["skip"])
        if mode == "text":
            op = skipped
        else:
            op = INVERSE[skipped]
            row = node("parse_int", term["cast"], row)
        left, right = (param, row) if mode == "number_right" else (row, param)
        conditions.append(node(op, term["test"], left, right))
    predicate = (
        conditions[0]
        if len(conditions) == 1
        else node("and", conditions[0]["offset"], *conditions)
    )
    collect = node(
        KEYS,
        item["insert"],
        node("parameter", 0, value=0),
        predicate,
        node("row_column", item["read"], value=item["key"]),
    )
    return node("return_value", item["result"], collect)


def joined(item, rows):
    def source(offset):
        # The receiver never supplies a data value or an inferred field label.
        return node("call", offset, node("receiver", offset))

    filtered = node(
        "static_call",
        item["helper"],
        source(item["source"]),
        *(node("parameter", 0, value=p) for p in item["arguments"]),
    )
    skipped = jump(rows, item["test"], item["step"])
    predicate = node(
        "contains" if skipped == "eq" else "not_contains",
        item["contains"],
        filtered,
        node("row_column", item["read"], value=item["key"]),
    )
    sources = node(
        "list_sources", item["sources"][0], *(source(i) for i in item["sources"])
    )
    collect = node(
        MERGE,
        item["insert"],
        sources,
        predicate,
        node("row_column", item["project"], value=item["column"]),
    )
    return node("return_value", item["result"], collect)


def link(data, slices, sites, facts):
    """A bound helper is mandatory. Unsupported callees leave the parent unresolved."""
    result = dict(slices)
    refs = {(s["caller"], s["offset"]): s["callee"] for s in sites}
    for method, item in data.items():
        if item["kind"] == KEYS:
            root = selected(item, facts[method])
        else:
            target = refs[method, item["helper"]]
            if data.get(target, {}).get("kind") != KEYS:
                result[method] = dict(
                    gap="unverified_collection", offset=item["helper"]
                )
                continue
            root = joined(item, facts[method])
        result[method] = dict(root=root)
    return result
