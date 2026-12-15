"""Conservative JVM templates for row iteration and indexed integer map joins."""

from collections import defaultdict

MAP_DESC = "(Ljava/util/List;I)Ljava/util/Map;"
LIST_DESC = "()Ljava/util/List;"
ITERATOR = "java/util/List.iterator:()Ljava/util/Iterator;"
NEXT = "java/util/Iterator.next:()Ljava/lang/Object;"
HAS_NEXT = "java/util/Iterator.hasNext:()Z"
PUT = "java/util/Map.put:(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;"
GET = "java/util/Map.get:(Ljava/lang/Object;)Ljava/lang/Object;"
UNBOX = "java/lang/Integer.intValue:()I"


def normalize(op, arg):
    if op.startswith("invoke"):
        return arg.partition("Method ")[2]
    if op in ("new", "checkcast"):
        return arg.partition("// class ")[2].strip('"')
    if op.startswith(("aload", "astore", "iload", "istore")):
        return op[-1] if "_" in op else arg
    if op.startswith("iconst_"):
        return op[7:]
    return arg


def match(ins, template):
    """Match a complete block. Repeated local names must refer to the same slot."""
    if len(ins) != len(template):
        return
    bindings = {}
    for (offset, op, arg), spec in zip(ins, template):
        tag, marker, instruction = spec.partition("|")
        if marker:
            bindings[tag] = str(offset)
            spec = instruction
        expected, _, test = spec.partition(" ")
        if expected == "index":
            if op not in ("bipush", "sipush") and not op.startswith("iconst_"):
                return
        elif op.split("_")[0] != expected:
            return
        if not test:
            continue
        value = normalize(op, arg)
        if test.startswith("$"):
            if not value.isdigit() or bindings.setdefault(test[1:], value) != value:
                return
        elif test.startswith(":"):
            if not value.endswith(test):
                return
        elif test != value:
            return
    return bindings


LOOP = [
    "invokeinterface " + ITERATOR,
    "astore $iterator",
    "loop|aload $iterator",
    "invokeinterface " + HAS_NEXT,
    "ifeq $end",
    "aload $iterator",
    "invokeinterface " + NEXT,
    "checkcast [Ljava/lang/String;",
    "astore $row",
]


def projection(ins):
    """Static (List, int) -> Map. Both array reads must use the iterated row."""
    if not ins or ins[0][1] != "new":
        return
    cls = normalize(*ins[0][1:])
    if cls not in ("java/util/LinkedHashMap", "java/util/HashMap", "java/util/TreeMap"):
        return
    spec = [
        "new " + cls,
        "dup",
        "invokespecial " + cls + '."<init>":()V',
        "astore $map",
        "aload 0",
        *LOOP,
        "aload $map",
        "aload $row",
        "index $key",
        "aaload",
        "aload $row",
        "iload 1",
        "aaload",
        "invokestatic java/lang/Integer.parseInt:(Ljava/lang/String;)I",
        "invokestatic java/lang/Integer.valueOf:(I)Ljava/lang/Integer;",
        "put|invokeinterface " + PUT,
        "pop",
        "goto $back",
        "exit|aload $map",
        "areturn",
    ]
    b = match(ins, spec)
    if (
        b
        and b["end"] == b["exit"]
        and b["back"] == b["loop"]
        and len({"0", "1", b["map"], b["iterator"], b["row"]}) == 5
    ):
        return [int(b["put"]), "map_projection", b["key"]]


def lookup(ins, end, layout=False):
    """Bind a scaled comparison to a single guarded Map.get and two list calls."""
    if end < 10:
        return
    # Validate the entire prefix. Reject extra stores, incoming branches and handlers.
    cls = normalize(*ins[6][1:])
    if cls not in ("java/util/TreeSet", "java/util/HashSet", "java/util/LinkedHashSet"):
        return
    prefix = [
        "aload 0",
        "getfield",
        "right|invokevirtual :" + LIST_DESC,
        "index $value",
        "helper|invokestatic :" + MAP_DESC,
        "astore $map",
        "new " + cls,
        "dup",
        "invokespecial " + cls + '."<init>":()V',
        "astore $out",
        "aload 0",
        "getfield",
        "left|invokevirtual :" + LIST_DESC,
        *LOOP,
        "aload $map",
        "aload $row",
        "index $lookup",
        "aaload",
        "get|invokeinterface " + GET,
        "checkcast java/lang/Integer",
        "astore $item",
        "aload $item",
        "ifnull $fail",
        "aload $item",
        "invokevirtual " + UNBOX,
        "ifgt $ok",
        "exception|new java/lang/IllegalStateException",
        "dup",
        "ldc",
        'invokespecial java/lang/IllegalStateException."<init>":(Ljava/lang/String;)V',
        "throw|athrow",
        "resume|aload $row",
        "index $column",
        "aaload",
        "invokestatic java/lang/Long.parseLong:(Ljava/lang/String;)J",
    ]
    if end != len(prefix) + 9:
        return
    b = match(ins[: end - 9], prefix)
    if (
        not b
        or len({"0", *(b[k] for k in ("map", "out", "iterator", "row", "item"))}) != 6
    ):
        return
    if (
        b["fail"] != b["exception"]
        or b["ok"] != b["resume"]
        or normalize(*ins[end - 6][1:]) != b["item"]
    ):
        return
    if not any(pos == int(b["end"]) for pos, _, _ in ins[end + 1 :]):
        return
    if any(
        op.endswith("switch")
        or (
            op.startswith(("if", "goto"))
            and int(arg) <= ins[end][0]
            and arg != b["loop"]
        )
        for _, op, arg in ins[end:]
    ):
        return
    if layout:
        return b
    return [
        ins[end][0],
        "indexed_lookup",
        ":".join(
            map(
                str,
                (
                    b["left"],
                    b["column"],
                    b["lookup"],
                    b["right"],
                    b["value"],
                    b["helper"],
                    b["get"],
                    b["throw"],
                ),
            )
        ),
    ]


def unique_paths(calls, anchors):
    """Index only direct unambiguous paths to a bus anchor."""
    ids = {}
    outgoing = defaultdict(list)
    for i, site in enumerate(calls):
        ids[site["caller"], site["offset"]] = i
        outgoing[site["caller"]].append(i)

    def path(method, offset):
        i = ids.get((method, offset))
        chain = []
        while i is not None and i not in chain and len(chain) < 64:
            chain.append(i)
            dst = calls[i]["callee"]
            if dst in anchors:
                return chain
            if len(outgoing[dst]) != 1:
                break
            i = outgoing[dst][0]
        return []

    return path


def operand_lineage(facts, sites, calls, anchors):
    """Resolve helper via its actual call site. Stop a bus path on any fan-out."""

    targets = {(s["caller"], s["offset"]): s["callee"] for s in sites}
    path = unique_paths(calls, anchors)
    result = []
    for method, rows in facts.items():
        comparisons = {pos for pos, k, _ in rows if k == "scaled_skip"}
        throws = {pos for pos, k, v in rows if (k, v) == ("operation", "throw")}
        for pos, kind, value in rows:
            if kind != "indexed_lookup" or pos not in comparisons:
                continue
            x, xc, xk, y, yc, invoke, get, fail = map(int, value.split(":"))
            helper = targets.get((method, invoke))
            projections = [
                (i, int(k))
                for i, t, k in facts.get(helper, [])
                if t == "map_projection"
            ]
            if len(projections) != 1 or fail not in throws:
                continue
            put, yk = projections[0]
            result.append(
                dict(
                    method=method,
                    offset=pos,
                    x=dict(source=x, column=xc, key=xk, path=path(method, x)),
                    y=dict(
                        source=y,
                        column=yc,
                        key=yk,
                        path=path(method, y),
                        helper=helper,
                        invoke=invoke,
                        put=put,
                        get=get,
                        throw_if_null_or_nonpositive=fail,
                    ),
                )
            )
    return result


PARSE = "java/lang/Integer.parseInt:(Ljava/lang/String;)I"
FOLD_LOCATIONS = (
    "mapped",
    "invoke",
    "rows",
    "get",
    "unbox",
    "parse",
    "product",
    "update",
    "exit",
)
FOLD_INDICES = ("mapped_column", "row_key", "row_column")


def reduction(ins):
    """Match a complete zero-based integer reduction over a List and a projected Map."""
    if not ins or ins[-1][1] != "ireturn":
        return
    head = [
        "aload 0",
        "getfield",
        "mapped|invokevirtual :" + LIST_DESC,
        "index $mapped_column",
        "invoke|invokestatic :" + MAP_DESC,
        "astore $map",
        "iconst 0",
        "istore $total",
        "aload 0",
        "getfield",
        "rows|invokevirtual :" + LIST_DESC,
        *LOOP,
        "iload $total",
    ]
    lookup = [
        "aload $map",
        "aload $row",
        "index $row_key",
        "aaload",
        "get|invokeinterface " + GET,
        "checkcast java/lang/Integer",
        "unbox|invokevirtual " + UNBOX,
    ]
    value = ["aload $row", "index $row_column", "aaload", "parse|invokestatic " + PARSE]
    for first, second in ((lookup, value), (value, lookup)):
        for op, kind in (("iadd", "add"), ("isub", "subtract")):
            tail = [
                "product|imul",
                "update|" + op,
                "istore $total",
                "goto $back",
                "endload|iload $total",
                "exit|ireturn",
            ]
            b = match(ins, [*head, *first, *second, *tail])
            if (
                b
                and b["end"] == b["endload"]
                and b["back"] == b["loop"]
                and len({"0", b["total"], b["iterator"], b["map"], b["row"]}) == 5
            ):
                return dict(
                    operator=kind,
                    **{k: int(b[k]) for k in (*FOLD_LOCATIONS, *FOLD_INDICES)},
                )


def validate_reduction(fold, method, refs, observations):
    if not isinstance(fold, dict) or set(fold) != {
        "operator",
        *FOLD_LOCATIONS,
        *FOLD_INDICES,
    }:
        raise ValueError("invalid reduction shape")
    operations = {(i, v) for i, k, v in observations if k == "operation"}

    def target(name):
        return refs.get((method, fold[name]), "")

    if not (
        method.endswith(")I")
        and fold["operator"] in ("add", "subtract")
        and all(
            type(fold[k]) is int and 0 <= fold[k] <= 65535
            for k in (*FOLD_LOCATIONS, *FOLD_INDICES)
        )
        and fold["mapped"]
        < fold["invoke"]
        < fold["rows"]
        < min(fold["get"], fold["parse"])
        and fold["get"]
        < fold["unbox"]
        < fold["product"]
        < fold["update"]
        < fold["exit"]
        and fold["parse"] < fold["product"]
        and target("mapped").endswith(":" + LIST_DESC)
        and target("rows").endswith(":" + LIST_DESC)
        and target("invoke").endswith(":" + MAP_DESC)
        and target("get") == GET
        and target("parse") == PARSE
        and target("unbox") == UNBOX
        and (fold["product"], "multiply") in operations
        and (fold["update"], fold["operator"]) in operations
    ):
        raise ValueError("invalid reduction references")


def bind_reduction(method, fold, targets, facts, path):
    helper = targets[method, fold["invoke"]]
    projection = [
        (i, int(v)) for i, k, v in facts.get(helper, []) if k == "map_projection"
    ]
    if len(projection) != 1:
        return
    put, key = projection[0]
    return dict(
        method=method,
        offset=fold["exit"],
        kind="integer_reduction",
        operator=fold["operator"],
        x=dict(
            source=fold["rows"],
            column=fold["row_column"],
            key=fold["row_key"],
            path=path(method, fold["rows"]),
        ),
        y=dict(
            source=fold["mapped"],
            column=fold["mapped_column"],
            key=key,
            path=path(method, fold["mapped"]),
            helper=helper,
            invoke=fold["invoke"],
            put=put,
            get=fold["get"],
            unbox=fold["unbox"],
        ),
    )


SET_ADD = "java/util/Set.add:(Ljava/lang/Object;)Z"


def selection(ins, rows):
    """Prove the destination, inserted column and returned set on the same loop."""
    if len(ins) < 10 or ins[-1][1] != "areturn":
        return
    end = len(ins) - 10
    pos, op, target = ins[end]
    if not op.startswith("if") or not any(
        i == pos and k == "scaled_skip" for i, k, _ in rows
    ):
        return
    layout = lookup(ins, end, layout=True)
    tail = match(
        ins[end + 1 :],
        [
            "aload $output",
            "aload $input",
            "index $column",
            "aaload",
            "insert|invokeinterface " + SET_ADD,
            "pop",
            "skip|goto $back",
            "exit|aload $output",
            "result|areturn",
        ],
    )
    if (
        layout
        and tail
        and target == tail["skip"]
        and tail["back"] == layout["loop"]
        and layout["end"] == tail["exit"]
        and layout["out"] == tail["output"]
        and layout["row"] == tail["input"]
    ):
        return dict(
            test=pos,
            **{k: int(tail[k]) for k in ("column", "insert", "skip", "result")},
        )


def validate_selection(item, method, refs, rows):
    if not isinstance(item, dict) or set(item) != {
        "test",
        "column",
        "insert",
        "skip",
        "result",
    }:
        raise ValueError("invalid set selection")
    if not (
        all(type(v) is int and 0 <= v <= 65535 for v in item.values())
        and item["test"] < item["insert"] < item["skip"] < item["result"]
        and method.endswith(")Ljava/util/Set;")
        and refs.get((method, item["insert"])) == SET_ADD
    ):
        raise ValueError("unbound selection")
    columns = [
        v for i, k, v in rows if item["test"] < i < item["insert"] and k == "constant"
    ]
    if columns != [str(item["column"])]:
        raise ValueError("unverified selection column")
    tests = [v for i, k, v in rows if i == item["test"] and k == "scaled_skip"]
    if not (
        len(tests) == 1
        and tests[0].split(":")[-1] == str(item["skip"])
        and any(i == item["test"] and k == "indexed_lookup" for i, k, v in rows)
        and any(
            i == item["insert"] and (k, v) == ("operation", "set_insert")
            for i, k, v in rows
        )
        and any(
            i == item["test"]
            and (k, v) == ("jump", tests[0].split(":")[1] + ":" + str(item["skip"]))
            for i, k, v in rows
        )
    ):
        raise ValueError("inconsistent selection branch")
