"""Recognize complete stream and grouped-map consumers of JVM function objects."""

from collections import defaultdict
import math
import re

from . import bootstrap as bs
from .columns import LOOP, ITERATOR, NEXT, HAS_NEXT, LIST_DESC, match
from .iterables import PARSE, distinct
from .returns import node, parameters, walk

STREAM = "Ljava/util/stream/Stream;"
COLLECTOR = "Ljava/util/stream/Collector;"
OPEN = "java/util/List.stream:()" + STREAM
MAP = "java/util/stream/Stream.map:(" + bs.FUNCTION + ")" + STREAM
FILTER = "java/util/stream/Stream.filter:(" + bs.PREDICATE + ")" + STREAM
JOIN = "java/util/stream/Collectors.joining:(Ljava/lang/CharSequence;)" + COLLECTOR
COLLECT = "java/util/stream/Stream.collect:(" + COLLECTOR + ")" + bs.OBJECT
CONSTRUCTOR = "java/lang/StringBuilder.<init>:()V"
APPEND = "java/lang/StringBuilder.append:(" + bs.STRING + ")Ljava/lang/StringBuilder;"
FINISH = "java/lang/StringBuilder.toString:()" + bs.STRING
TREE = "java/util/TreeMap.<init>:()V"
BOX = "java/lang/Double.valueOf:(D)" + bs.DOUBLE
MERGE = "java/util/Map.merge:(" + bs.OBJECT * 2 + bs.BIFUNCTION + ")" + bs.OBJECT
SYMBOLS = {b":": "colon", b",": "comma", b";": "semicolon"}
MAX_STEPS = 8
MAX_COLUMN = 255


def require(value):
    if not value:
        raise ValueError("inconsistent function linkage or pipeline")


def bindings(ins, method, bytecode):
    return [
        bytecode.binding(method, pos, arg)
        for pos, op, arg in ins
        if op == "invokedynamic"
    ]


def dictionary(values, names):
    return {k: int(values[k]) for k in names.split()}


def join_pattern(ins, method, bytecode, links):
    args = parameters(method)
    if not method.endswith(")" + bs.STRING) or any(a != "I" for a in args):
        return
    head = match(
        ins[:4],
        [
            "aload 0",
            "getfield",
            "source|invokevirtual :" + LIST_DESC,
            "open|invokeinterface " + OPEN,
        ],
    )
    tail = match(
        ins[-5:],
        [
            "delimiter|ldc",
            "join|invokestatic " + JOIN,
            "collect|invokeinterface " + COLLECT,
            "checkcast java/lang/String",
            "result|areturn",
        ],
    )
    if not head or not tail or not (1 <= len(links) <= MAX_STEPS):
        return
    symbol = SYMBOLS.get(bytecode.constant(method, int(tail["delimiter"])))
    if not symbol:
        return
    steps = []
    i = 4
    for j, link in enumerate(links):
        mapping = j == len(links) - 1
        if bs.role(link) != ("map" if mapping else "filter"):
            return
        count = len(parameters(link["factory"]))
        stage = match(
            ins[i : i + count + 2],
            [
                *(f"iload $capture{n}" for n in range(count)),
                "link|invokedynamic",
                "at|invokeinterface " + (MAP if mapping else FILTER),
            ],
        )
        if not stage or link["offset"] != int(stage["link"]):
            return
        captures = [int(stage["capture" + str(k)]) - 1 for k in range(count)]
        if any(not 0 <= x < len(args) for x in captures):
            return
        steps.append(dict(captures=captures, **dictionary(stage, "link at")))
        i += count + 2
    if i == len(ins) - 5:
        return dict(
            kind="join",
            steps=steps,
            symbol=symbol,
            **dictionary({**head, **tail}, "source open delimiter join collect result"),
        )


def concat_pattern(ins, method, bytecode):
    if not method.endswith(":(" + bs.ROW + ")" + bs.STRING):
        return
    head = match(
        ins[:3],
        [
            "new java/lang/StringBuilder",
            "dup",
            'init|invokespecial java/lang/StringBuilder."<init>":()V',
        ],
    )
    tail = match(ins[-2:], ["finish|invokevirtual " + FINISH, "result|areturn"])
    if not head or not tail:
        return
    i, parts = 3, []
    while i < len(ins) - 2 and len(parts) < 16:
        row = match(
            ins[i : i + 4],
            [
                "aload 0",
                "index $column",
                "offset|aaload",
                "append|invokevirtual " + APPEND,
            ],
        )
        if row:
            if int(row["column"]) > MAX_COLUMN:
                return
            parts.append(dictionary(row, "offset column append"))
            i += 4
            continue
        literal = match(
            ins[i : i + 2], ["offset|ldc", "append|invokevirtual " + APPEND]
        )
        if not literal:
            return
        symbol = SYMBOLS.get(bytecode.constant(method, int(literal["offset"])))
        if not symbol:
            return
        parts.append(dict(symbol=symbol, **dictionary(literal, "offset append")))
        i += 2
    if i == len(ins) - 2 and any("column" in p for p in parts):
        return dict(
            kind="concat",
            parts=parts,
            **dictionary({**head, **tail}, "init finish result"),
        )


def group_pattern(ins, method, links):
    if (
        not method.endswith(":()Ljava/util/Map;")
        or len(links) != 1
        or bs.role(links[0]) not in bs.REDUCERS.values()
    ):
        return
    values = match(
        ins,
        [
            "new java/util/TreeMap",
            "dup",
            'init|invokespecial java/util/TreeMap."<init>":()V',
            "astore $out",
            "aload 0",
            "getfield",
            "source|invokevirtual :" + LIST_DESC,
            *LOOP,
            "aload $out",
            "aload $row",
            "index $key",
            "key_read|aaload",
            "aload $row",
            "index $value",
            "value_read|aaload",
            "parse|invokestatic " + PARSE,
            "convert|i2d",
            "scale|ldc2",
            "divide|ddiv",
            "box|invokestatic " + BOX,
            "link|invokedynamic",
            "merge|invokeinterface " + MERGE,
            "pop",
            "goto $back",
            "exit|aload $out",
            "result|areturn",
        ],
    )
    if (
        not values
        or values["exit"] != values["end"]
        or values["loop"] != values["back"]
        or not distinct(values, ("out", "iterator", "row"), 1)
        or max(int(values[k]) for k in ("key", "value")) > MAX_COLUMN
        or int(values["link"]) != links[0]["offset"]
    ):
        return
    return dict(
        kind="group",
        **dictionary(
            values,
            "init source key key_read value value_read parse convert scale divide box link merge result",
        ),
    )


def inspect(data, bytecode, method, static, block, rows):
    ins = [
        (int(i), op, arg.strip())
        for i, op, arg in re.findall(
            r"^\s*(\d+):\s+([a-z][a-z_0-9]*)([^\n]*)", block, re.M
        )
    ]
    links = bindings(ins, method, bytecode)
    data["sites"].extend(links)
    if (
        not ins
        or "Exception table:" in block
        or len(ins) > 512
        or [i for i, _, _ in ins] != sorted({i for i, _, _ in ins})
        or ins[0][0]
    ):
        return
    if static:
        pattern = concat_pattern(ins, method, bytecode)
    elif links:
        pattern = join_pattern(ins, method, bytecode, links) or group_pattern(
            ins, method, links
        )
    else:
        return
    if pattern and pattern["kind"] == "group":
        scale = divisor(rows, pattern["scale"])
        if scale is None:
            return
    if pattern:
        data["patterns"][method] = pattern


def divisor(rows, offset):
    values = [v for i, k, v in rows if i == offset and k == "operand"]
    if len(values) == 1:
        x = float(values[0])
        if math.isfinite(x) and x > 0:
            return values[0]


def offset(i):
    return type(i) is int and 0 <= i < 65536


def ordered(values):
    require(all(offset(i) for i in values) and values == sorted(set(values)))


def row_column(rows, i, col):
    require(type(col) is int and 0 <= col <= MAX_COLUMN)
    width = 1 if col <= 5 else 2 if col <= 127 else 3
    require(
        [i, "operation", "array_read"] in rows
        and [i - width, "constant", str(col)] in rows
    )


def validate_pattern(method, rec, refs, links, rows):
    kind = rec["kind"]
    ref_items = sorted(refs.items())
    if kind == "concat":
        require(
            set(rec) == {"kind", "parts", "init", "finish", "result"}
            and method.endswith(":(" + bs.ROW + ")" + bs.STRING)
            and not links
            and isinstance(rec["parts"], list)
            and 1 <= len(rec["parts"]) <= 16
        )
        places = [rec["init"]]
        expected = [(rec["init"], CONSTRUCTOR)]
        for part in rec["parts"]:
            require(
                set(part)
                in ({"offset", "column", "append"}, {"offset", "symbol", "append"})
            )
            places.extend([part["offset"], part["append"]])
            expected.append((part["append"], APPEND))
            if "column" in part:
                row_column(rows, part["offset"], part["column"])
            else:
                require(part["symbol"] in SYMBOLS.values())
        require(any("column" in p for p in rec["parts"]))
        ordered([*places, rec["finish"], rec["result"]])
        require([*expected, (rec["finish"], FINISH)] == ref_items)
        return
    source = rec["source"]
    require(refs.get(source, "").endswith(":" + LIST_DESC))
    if kind == "join":
        args = parameters(method)
        require(
            set(rec)
            == {
                "kind",
                "steps",
                "source",
                "open",
                "symbol",
                "delimiter",
                "join",
                "collect",
                "result",
            }
            and method.endswith(")" + bs.STRING)
            and all(a == "I" for a in args)
            and rec["symbol"] in SYMBOLS.values()
            and isinstance(rec["steps"], list)
            and 1 <= len(rec["steps"]) == len(links) <= MAX_STEPS
        )
        places = [source, rec["open"]]
        expected = [(source, refs[source]), (rec["open"], OPEN)]
        for j, step in enumerate(rec["steps"]):
            mapping = j == len(links) - 1
            require(set(step) == {"captures", "link", "at"} and step["link"] in links)
            link = links[step["link"]]
            require(bs.role(link) == ("map" if mapping else "filter"))
            require(
                isinstance(step["captures"], list)
                and len(step["captures"]) == len(parameters(link["factory"]))
                and all(type(i) is int and 0 <= i < len(args) for i in step["captures"])
            )
            places.extend([step["link"], step["at"]])
            require(step["at"] == step["link"] + 5)
            expected.append((step["at"], MAP if mapping else FILTER))
        ordered([*places, rec["delimiter"], rec["join"], rec["collect"], rec["result"]])
        require(
            [*expected, (rec["join"], JOIN), (rec["collect"], COLLECT)] == ref_items
        )
    else:
        names = "init source key_read value_read parse convert scale divide box link merge result".split()
        require(
            kind == "group"
            and set(rec) == {"kind", "key", "value", *names}
            and method.endswith(":()Ljava/util/Map;")
            and len(links) == 1
            and rec["link"] in links
            and bs.role(links[rec["link"]]) in bs.REDUCERS.values()
        )
        ordered([rec[k] for k in names])
        row_column(rows, rec["key_read"], rec["key"])
        row_column(rows, rec["value_read"], rec["value"])
        require(
            divisor(rows, rec["scale"]) is not None
            and [rec["divide"], "operation", "divide"] in rows
            and [rec["merge"], "operation", "merge"] in rows
            and rec["merge"] == rec["link"] + 5
            and [v for _, v in ref_items]
            == [TREE, refs[source], ITERATOR, HAS_NEXT, NEXT, PARSE, BOX, MERGE]
            and all(
                refs.get(rec[k]) == v
                for k, v in (
                    ("init", TREE),
                    ("parse", PARSE),
                    ("box", BOX),
                    ("merge", MERGE),
                )
            )
        )


def validate(data, methods, sites, gaps, facts, slices):
    require(
        isinstance(data, dict)
        and set(data) == {"sites", "patterns"}
        and isinstance(data["sites"], list)
        and isinstance(data["patterns"], dict)
    )
    refs = defaultdict(dict)
    for s in sites:
        refs[s["caller"]][s["offset"]] = s["callee"]
    locations = [
        (g["caller"], g["offset"]) for g in gaps if g["kind"] == "dynamic_site"
    ]
    require(len(locations) == len(set(locations)) == len(data["sites"]))
    base = {"caller", "offset", "pool", "bootstrap"}
    full = base | {"name", "factory", "erased", "actual", "target"}
    groups = defaultdict(dict)
    pool = {}
    for link in data["sites"]:
        mid, pos = link["caller"], link["offset"]
        require(
            mid in methods
            and offset(pos)
            and pos not in groups[mid]
            and pos not in refs[mid]
            and offset(link["pool"])
            and 0 < link["pool"] < 65535
            and offset(link["bootstrap"])
        )
        key = (mid.partition(".")[0], link["pool"])
        binding = {k: v for k, v in link.items() if k not in ("caller", "offset")}
        require(pool.setdefault(key, binding) == binding)
        if "gap" in link:
            require(set(link) == base | {"gap"} and link["gap"] in bs.UNSUPPORTED)
        else:
            require(
                set(link) == full and all(isinstance(link[k], str) for k in full - base)
            )
            role = bs.role(link)
            require(role)
            if role in ("map", "filter"):
                require(
                    link["target"] in methods and "static" in methods[link["target"]]
                )
        groups[mid][pos] = link
    require(all(i in groups[m] for m, i in locations))
    for method, rec in data["patterns"].items():
        require(
            method in slices
            and "gap" in slices[method]
            and ("static" in methods[method]) == (rec["kind"] == "concat")
        )
        validate_pattern(
            method, rec, refs[method], groups[method], facts.get(method, [])
        )


def derived_concat(rec):
    parts = []
    for p in rec["parts"]:
        pos = p["offset"]
        if "column" in p:
            i = p["column"]
            width = 1 if i <= 5 else 2 if i <= 127 else 3
            parts.append(
                node(
                    "array_index",
                    pos,
                    node("parameter", 0, value=0),
                    node("literal", pos - width, value=i),
                )
            )
        else:
            parts.append(node(p["symbol"], pos))
    return node(
        "return_value", rec["result"], node("concat_text", rec["finish"], *parts)
    )


def callback_body(item, captures):
    """Do not infer the effects of opaque callbacks from their interface type."""
    root = item.get("root")
    if not root or root["op"] != "return_value":
        return False
    has_column = False
    for term in walk(root):
        op = term["op"]
        if op == "array_index":
            array, index = term["children"]
            if (
                array["op"] != "parameter"
                or array["value"] != captures
                or index["op"] != "literal"
                or not 0 <= index["value"] <= MAX_COLUMN
            ):
                return False
            has_column = True
        elif op not in (
            "choose",
            "eq",
            "ne",
            "gt",
            "lt",
            "ge",
            "le",
            "parameter",
            "literal",
            "parse_int",
            "return_value",
            "concat_text",
            *SYMBOLS.values(),
        ):
            return False
    return has_column


def derived_group(rec, source, reducer, rows):
    value = node("row_column", rec["value_read"], value=rec["value"])
    number = node("as_double", rec["convert"], node("parse_int", rec["parse"], value))
    scaled = node(
        "divide_double",
        rec["divide"],
        number,
        node("decimal", rec["scale"], value=divisor(rows, rec["scale"])),
    )
    grouped = node(
        "group_sorted",
        rec["merge"],
        source,
        node("row_column", rec["key_read"], value=rec["key"]),
        scaled,
        node("reduce_" + reducer, rec["link"]),
    )
    return node("return_value", rec["result"], grouped)


def derived_join(rec, source, links):
    current = source
    for step in rec["steps"]:
        link = links[step["link"]]
        capture = [node("parameter", step["link"], value=i) for i in step["captures"]]
        callback = dict(
            node("callback", step["link"], *capture, node("current_row", step["link"])),
            callee=link["target"],
        )
        current = node(bs.role(link) + "_rows", step["at"], current, callback)
    body = node(
        "join_text", rec["collect"], current, node(rec["symbol"], rec["delimiter"])
    )
    return node("return_value", rec["result"], body)


def link(data, slices, facts):
    """Only consumed, understood functions may contribute to an expression."""
    result = dict(slices)
    groups = defaultdict(dict)
    for record in data["sites"]:
        groups[record["caller"]][record["offset"]] = dict(record)
    for method, rec in data["patterns"].items():
        if rec["kind"] == "concat":
            result[method] = dict(root=derived_concat(rec))
    for method, rec in data["patterns"].items():
        if rec["kind"] == "concat":
            continue
        links = groups[method]
        source = node("call", rec["source"], node("receiver", rec["source"]))
        if rec["kind"] == "group":
            record = links[rec["link"]]
            root = derived_group(rec, source, bs.role(record), facts[method])
            record.update(consumer=rec["merge"])
        else:
            invalid = next(
                (
                    s
                    for s in rec["steps"]
                    if not callback_body(
                        result.get(links[s["link"]]["target"], {}), len(s["captures"])
                    )
                ),
                None,
            )
            if invalid:
                result[method] = dict(gap="unverified_callback", offset=invalid["link"])
                continue
            root = derived_join(rec, source, links)
            for s in rec["steps"]:
                links[s["link"]].update(consumer=s["at"], captures=s["captures"])
        result[method] = dict(root=root)
    evidence = []
    for method in sorted(groups):
        for _, link in sorted(groups[method].items()):
            state = (
                "consumed"
                if "consumer" in link
                else "unsupported"
                if "gap" in link
                else "bound_only"
            )
            evidence.append(dict(link, status=state, role=bs.role(link)))
    return result, evidence


def verify_report(report):
    """Check that every returned callback has exactly one matching consumer and target."""
    functions = report.get("functions", {})
    visible = {}
    for method, item in report.get("returns", {}).items():
        if "root" not in item:
            continue
        for part in walk(item["root"]):
            op = part["op"]
            if op not in ("map_rows", "filter_rows", "group_sorted"):
                continue
            fn = part["children"][-1]
            key = (method, fn["offset"])
            require(key not in visible)
            if op == "group_sorted":
                require(fn["op"] in ("reduce_sum", "reduce_min", "reduce_max"))
                visible[key] = (part["offset"], fn["op"][7:], None, [])
            else:
                args = fn["children"]
                require(
                    fn["op"] == "callback"
                    and args[-1]["op"] == "current_row"
                    and all(a["op"] == "parameter" for a in args[:-1])
                    and callback_body(
                        report["returns"].get(fn["callee"], {}), len(args) - 1
                    )
                )
                visible[key] = (
                    part["offset"],
                    op[:-5],
                    fn["callee"],
                    [a["value"] for a in args[:-1]],
                )
    if not functions:
        require(not visible)
        return
    require(functions["schema"] == "akg.functions/1")
    gaps = {
        (g["caller"], g["offset"])
        for g in report["gaps"]
        if g["kind"] == "dynamic_site"
    }
    seen = set()
    for site in functions["sites"]:
        key = (site["caller"], site["offset"])
        require(key not in seen and offset(key[1]) and bs.role(site) == site["role"])
        seen.add(key)
        if site["status"] != "consumed":
            require(
                site["status"] == ("unsupported" if "gap" in site else "bound_only")
                and key in gaps
                and "consumer" not in site
            )
            continue
        require(key not in gaps and site["role"] and offset(site["consumer"]))
        if key[0] not in report["returns"]:
            continue
        require(key in visible)
        at, role, target, captures = visible.pop(key)
        require(
            at == site["consumer"]
            and role == site["role"]
            and captures == site.get("captures", [])
            and all(type(i) is int for i in site.get("captures", []))
            and len(captures) == len(parameters(site["factory"]))
        )
        if target:
            require(site["target"] == target)
    require(not visible and gaps <= seen)
