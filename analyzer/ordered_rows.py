"""Recognize a complete enhanced-for filter returning a fresh, ordered ArrayList."""

import re
from .columns import HAS_NEXT, ITERATOR, LIST_DESC, LOOP, NEXT, match, unique_paths
from .facts import INVERSE
from .iterables import PARSE, column, distinct, jump, ordered, term
from .returns import node

SCHEMA = "akg.ordered-rows/1"
SIGNATURE = ":(I)Ljava/util/List;"
INSERT = "java/util/List.add:(Ljava/lang/Object;)Z"
CREATE = "java/util/ArrayList.<init>:()V"
SWAP = {"lt": "gt", "le": "ge", "gt": "lt", "ge": "le", "eq": "eq", "ne": "ne"}


def require(condition):
    if not condition:
        raise ValueError("invalid ordered row loop")


def extract(block, method, static):
    if static or not method.endswith(SIGNATURE) or "Exception table:" in block:
        return
    ins = [
        (int(i), op, arg.strip())
        for i, op, arg in re.findall(
            r"^\s*(\d+):\s+([a-z][a-z_0-9]*)([^\n]*)", block, re.M
        )
    ]
    if (
        len(ins) != 31
        or ins[0][0] != 0
        or sorted({i for i, _, _ in ins}) != [i for i, _, _ in ins]
    ):
        return
    head = match(
        ins[:16],
        [
            "new java/util/ArrayList",
            "dup",
            'invokespecial java/util/ArrayList."<init>":()V',
            "astore $output",
            "aload 0",
            "getfield",
            "source|invokevirtual :" + LIST_DESC,
            *LOOP,
        ],
    )
    if not head or not distinct(head, ("output", "iterator", "row"), 2):
        return
    tail = match(
        ins[22:],
        [
            "aload " + head["output"],
            "aload " + head["row"],
            "index $key",
            "project|aaload",
            "insert|invokeinterface " + INSERT,
            "pop",
            "skip|goto " + head["loop"],
            "exit|aload " + head["output"],
            "result|areturn",
        ],
    )
    if not tail or head["end"] != tail["exit"] or int(tail["key"]) > 255:
        return
    test = term(ins[16:22], head["row"], tail["skip"], [None, "I"])
    if not test or test["mode"] not in ("number_left", "number_right"):
        return
    return dict(
        source=int(head["source"]),
        loop=int(head["loop"]),
        more=ins[10][0],
        guard=ins[11][0],
        next=ins[13][0],
        parameter=ins[20 if test["mode"] == "number_left" else 16][0],
        **{k: v for k, v in test.items() if k not in ("param", "mode")},
        **{k: int(v) for k, v in tail.items()},
    )


def validate(data, methods, sites, facts, slices):
    require(isinstance(data, dict))
    calls = {m: {} for m in data}
    for site in sites:
        if site["caller"] in calls:
            calls[site["caller"]][site["offset"]] = site["callee"]
    for method, item in data.items():
        require(
            method in methods
            and method.endswith(SIGNATURE)
            and "static" not in methods[method]
            and "gap" in slices.get(method, {})
        )
        refs = calls[method]
        verify_pattern(item, facts.get(method, []))
        i = item
        source = refs.get(i["source"], "")
        require(
            source.endswith(":" + LIST_DESC)
            and refs
            == {
                4: CREATE,
                i["source"]: source,
                i["source"] + 3: ITERATOR,
                i["more"]: HAS_NEXT,
                i["next"]: NEXT,
                i["cast"]: PARSE,
                i["insert"]: INSERT,
            }
        )


def verify_pattern(i, rows):
    require(
        isinstance(i, dict)
        and set(i)
        == {
            "source",
            "loop",
            "more",
            "guard",
            "next",
            "column",
            "read",
            "cast",
            "parameter",
            "test",
            "key",
            "project",
            "insert",
            "skip",
            "exit",
            "result",
        }
        and all(type(v) is int for v in i.values())
    )
    first = i["parameter"] < i["read"]
    expression = [i["read"], i["cast"]]
    expression.insert(0 if first else 2, i["parameter"])
    ordered(
        4,
        i["source"],
        i["source"] + 3,
        i["loop"],
        i["more"],
        i["guard"],
        i["next"],
        *expression,
        i["test"],
        i["project"],
        i["insert"],
        i["skip"],
        i["exit"],
        i["result"],
    )
    column(rows, i["read"], i["column"])
    column(rows, i["project"], i["key"])
    require(
        [i["source"] - 3, "operation", "field_read"] in rows
        and [i["cast"], "operation", "parse_integer"] in rows
        and i["source"] in (12, 13)
        and i["loop"] - i["source"] in (9, 10)
        and i["more"] - i["loop"] in (1, 2)
        and i["guard"] == i["more"] + 5
        and i["next"] - i["guard"] in (4, 5)
        and i["cast"] == i["read"] + 1
        and i["test"] - i["cast"] == (3 if first else 4)
        and (
            i["parameter"] - i["next"] in (9, 10)
            if first
            else i["parameter"] == i["cast"] + 3
        )
        and i["project"] + 1 == i["insert"]
        and i["insert"] + 6 == i["skip"]
        and i["skip"] + 3 == i["exit"]
        and i["result"] - i["exit"] in (1, 2)
        and sum(k == "jump" for _, k, _ in rows) == 2
        and jump(rows, i["guard"], i["exit"]) == "eq"
    )
    return jump(rows, i["test"], i["skip"])


def root(i, rows):
    op = INVERSE[verify_pattern(i, rows)]
    # Canonical orientation is parsed column on the left, even for x <= row.
    if i["parameter"] < i["read"]:
        op = SWAP[op]
    source = node("call", i["source"], node("receiver", i["source"] - 3))
    test = node(
        op,
        i["test"],
        node("parse_int", i["cast"], node("row_column", i["read"], value=i["column"])),
        node("parameter", i["parameter"], value=0),
    )
    key = node("row_column", i["project"], value=i["key"])
    return node(
        "return_value", i["result"], node("append_rows", i["insert"], source, test, key)
    )


def link(data, slices, facts):
    result = dict(slices)
    for method, item in data.items():
        result[method] = dict(root=root(item, facts[method]))
    return result


def verify_report(report):
    """Rebuild the predicate and path before using an imported row binding."""
    from .field import encode

    patterns = report.get("ordered_rows", {})
    if "ordered_rows" in report:
        require(
            set(patterns) == {"schema", "patterns"} and patterns["schema"] == SCHEMA
        )
        require(isinstance(patterns["patterns"], dict))
    indexed = patterns.get("patterns", {})
    seen = set()
    paths = unique_paths(report["calls"], report["anchors"]) if indexed else None
    entries = {u["entry"]: i for i, u in enumerate(report.get("units", ()))}
    calls = {}
    if indexed:
        for k, call in enumerate(report["calls"]):
            if call["caller"] not in indexed:
                continue
            key = (call["caller"], call["offset"])
            require(key not in calls)
            calls[key] = (k, call["callee"])
    for method, result in report.get("returns", {}).items():
        tree = result.get("root", {})
        if (
            tree.get("op") != "return_value"
            or tree["children"][0]["op"] != "append_rows"
        ):
            continue
        require(method in indexed and method.endswith(SIGNATURE))
        expected = root(indexed[method], report["facts"][method])
        src = expected["children"][0]["children"][0]
        key = (method, src["offset"])
        require(key in calls)
        idx, target = calls[key]
        require(target.endswith(":" + LIST_DESC))
        src.update(callee=target, site=idx)
        if target in entries:
            src["unit"] = entries[target]
        else:
            src["path"] = paths(method, src["offset"])
        require(encode(tree) == encode(expected))
        seen.add(method)
    require(seen == set(indexed))
