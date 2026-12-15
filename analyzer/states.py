"""Bounded state decisions. No constant text is copied into a field package."""

from copy import deepcopy
from hashlib import sha256
import json
import re

from .columns import LOOP, LIST_DESC, PUT, ITERATOR, NEXT, HAS_NEXT, match, normalize
from .facts import number, INVERSE
from .returns import node, walk

SCHEMA = "akg.state-decisions/1"
TREE = "java/util/TreeMap"
EQUALS = "java/lang/String.equals:(Ljava/lang/Object;)Z"
PARSE = "java/lang/Integer.parseInt:(Ljava/lang/String;)I"
ABS = "java/lang/Math.abs:(I)I"
HEAD = [
    "new " + TREE,
    "dup",
    "invokespecial " + TREE + '."<init>":()V',
    "astore 1",
    "aload 0",
    "getfield",
    "invokevirtual :" + LIST_DESC,
    *LOOP,
    "aload 1",
    "aload $row",
    "index $key",
    "aaload",
]
TAIL = [
    "put|invokeinterface " + PUT,
    "pop",
    "goto $back",
    "exit|aload 1",
    "result|areturn",
]
LIMIT = 8


def require(ok):
    if not ok:
        raise ValueError("inconsistent state decision")


def book(values):
    """Use positions in an independently approved, ordered code list."""
    require(
        isinstance(values, list)
        and len(values) <= 128
        and all(
            isinstance(v, str) and re.fullmatch("[a-zA-Z0-9_.-]{1,32}", v)
            for v in values
        )
        and len(set(values)) == len(values)
    )
    revision = sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()
    return dict(revision=revision, size=len(values))


def helper(root):
    if root.get("op") != "choose":
        return False
    pure = {
        "choose",
        "return_value",
        "parameter",
        "literal",
        "abs",
        "opaque_string",
        *INVERSE,
    }
    return all(
        n["op"] in pure
        and (n["op"] != "return_value" or n["children"][0]["op"] == "opaque_string")
        for n in walk(root)
    )


def parse_map(ins, literal):
    """Only accept the entire TreeMap loop, including the shared put and back edge."""
    head, tail = match(ins[: len(HEAD)], HEAD), match(ins[-len(TAIL) :], TAIL)
    if (
        not head
        or not tail
        or (
            head["iterator"] != "2"
            or head["row"] != "3"
            or head["end"] != tail["exit"]
            or head["loop"] != tail["back"]
            or int(head["key"]) > 255
        )
    ):
        return
    parts = []
    i, end = len(HEAD), len(ins) - len(TAIL)
    while i < end - 1 and len(parts) < LIMIT:
        token = None
        if ins[i][1] in ("ldc", "ldc_w"):
            token = literal(ins[i])
            i += 1
        field = match(ins[i : i + 3], ["aload 3", "index $column", "read|aaload"])
        if not field or int(field["column"]) > 255:
            return
        i += 3
        at, op, arg = ins[i]
        if token:
            if op != "invokevirtual" or normalize(op, arg) != EQUALS:
                return
            bound = dict(token=token)
        else:
            if op != "invokestatic" or normalize(op, arg) != PARSE:
                return
            bound = dict(limit=0)
        i += 1
        if not token and not ins[i][1].startswith("if"):
            offset, op, arg = ins[i]
            threshold = number(op, arg)
            if not threshold or not re.fullmatch("-?[0-9]+", threshold):
                return
            bound = dict(limit=int(threshold), constant=offset)
            i += 1
        jump, op, target = ins[i]
        prefix = "if_icmp" if "constant" in bound else "if"
        if not op.startswith(prefix) or op[len(prefix) :] not in INVERSE:
            return
        test = INVERSE[op[len(prefix) :]]
        if token and test not in ("eq", "ne"):
            return
        if int(target) != ins[i + 3][0] or ins[i + 2][1:] != ("goto", tail["put"]):
            return
        parts.append(
            dict(
                column=int(field["column"]),
                read=int(field["read"]),
                invoke=at,
                test=test,
                jump=jump,
                target=int(target),
                result=literal(ins[i + 1]),
                **bound,
            )
        )
        i += 3
    if parts and i == end - 1:
        return dict(
            key=int(head["key"]),
            read=ins[len(HEAD) - 1][0],
            cases=parts,
            fallback=literal(ins[i]),
            put=int(tail["put"]),
            result=int(tail["result"]),
        )


class Scan:
    def __init__(self, values):
        self.payload = dict(book=book(values), maps={}, helpers={})
        self.index = {v.encode("ascii"): i for i, v in enumerate(values)}

    def inspect(self, method, static, block, bytecode, result):
        is_map = (
            method.endswith(":()Ljava/util/Map;") and not static and "gap" in result
        )
        is_helper = (
            static
            and re.search(r":\([IZ]{1,16}\)Ljava/lang/String;$", method)
            and helper(result.get("root", {}))
        )
        if not (is_map or is_helper) or "Exception table:" in block:
            return
        ins = [
            (int(k), op, arg.strip())
            for k, op, arg in re.findall(
                r"^\s*(\d+):\s+([a-z][a-z_0-9]*)([^\n]*)", block, re.M
            )
        ]

        def literal(instruction):
            offset, op, _ = instruction
            require(op in ("ldc", "ldc_w"))
            raw = bytecode.constant(method, offset)
            require(raw is not None)
            return dict(offset=offset, index=self.index.get(raw))

        if is_map:
            try:
                pattern = parse_map(ins, literal)
            except (ValueError, IndexError, KeyError):
                return
            if pattern:
                self.payload["maps"][method] = pattern
        elif is_helper:
            positions = {
                n["offset"] for n in walk(result["root"]) if n["op"] == "opaque_string"
            }
            if not positions or len(positions) > 32:
                return
            codes = []
            for entry in ins:
                offset, op, arg = entry
                if offset in positions:
                    codes.append(literal(entry))
                elif op == "invokestatic" and normalize(op, arg) == ABS:
                    continue
                elif not (
                    op.startswith(("iload", "iconst_", "if"))
                    or op in ("bipush", "sipush", "areturn")
                ):
                    return
            if len(codes) == len(positions):
                self.payload["helpers"][method] = codes


def integer(n, low=0, high=65535):
    return type(n) is int and low <= n <= high


def verify_token(token, size):
    require(
        isinstance(token, dict)
        and set(token) == {"offset", "index"}
        and integer(token["offset"])
        and (token["index"] is None or integer(token["index"], 0, size - 1))
    )
    return token["offset"]


def verify_map(pattern, size, evidence, calls):
    """Check every branch against methods, typed facts and the single write site."""
    require(
        isinstance(pattern, dict)
        and set(pattern) == {"key", "read", "cases", "fallback", "put", "result"}
    )
    require(isinstance(pattern["cases"], list) and 1 <= len(pattern["cases"]) <= LIMIT)
    require(all(integer(pattern[k]) for k in ("read", "put", "result")))
    put = pattern["put"]
    expected = {
        4: TREE + ".<init>:()V",
        12: calls.get(12),
        15: ITERATOR,
        22: HAS_NEXT,
        31: NEXT,
        put: PUT,
    }
    require(
        expected[12]
        and expected[12].endswith(":" + LIST_DESC)
        and pattern["result"] == put + 10
        and [9, "operation", "field_read"] in evidence
        and [27, "jump", f"eq:{put + 9}"] in evidence
    )

    def column(at, start, index):
        require(integer(index, 0, 255) and integer(at))
        width = 1 if index <= 5 else 2 if index <= 127 else 3
        require(
            at == start + 1 + width
            and [start + 1, "constant", str(index)] in evidence
            and [at, "operation", "array_read"] in evidence
        )

    column(pattern["read"], 41, pattern["key"])
    start = pattern["read"] + 1
    for case in pattern["cases"]:
        require(isinstance(case, dict))
        string = "token" in case
        keys = {"column", "read", "invoke", "test", "jump", "target", "result"}
        keys |= {"token"} if string else {"limit"}
        if not string and "constant" in case:
            keys.add("constant")
        require(set(case) == keys)
        require(all(integer(case[k]) for k in ("read", "invoke", "jump", "target")))
        at, jump, target = case["invoke"], case["jump"], case["target"]
        require(at == case["read"] + 1 and case["test"] in INVERSE)
        if string:
            require(
                verify_token(case["token"], size) == start
                and case["test"] in {"eq", "ne"}
                and jump == at + 3
            )
            width = 1 if case["column"] <= 5 else 2 if case["column"] <= 127 else 3
            base = case["read"] - 1 - width
            require(base - start in (2, 3))
            start = base
            expected[at] = EQUALS
        else:
            expected[at] = PARSE
            require([at, "operation", "parse_integer"] in evidence)
            limit = case["limit"]
            require(integer(limit, -(2**31), 2**31 - 1))
            if "constant" in case:
                require(
                    integer(case["constant"])
                    and case["constant"] == at + 3
                    and 1 <= jump - case["constant"] <= 3
                    and [case["constant"], "constant", str(limit)] in evidence
                )
            else:
                require(jump == at + 3 and limit == 0)
        column(case["read"], start, case["column"])
        require(
            [jump, "jump", INVERSE[case["test"]] + ":" + str(target)] in evidence
            and verify_token(case["result"], size) == jump + 3
            and target - jump in (8, 9)
        )
        start = target
    require(verify_token(pattern["fallback"], size) == start and put - start in (2, 3))
    require(expected == calls)


def validate(payload, methods, sites, facts, returns):
    require(isinstance(payload, dict) and set(payload) == {"book", "maps", "helpers"})
    info = payload["book"]
    require(
        isinstance(info, dict)
        and set(info) == {"revision", "size"}
        and re.fullmatch("[a-f0-9]{64}", info["revision"])
        and integer(info["size"], 0, 128)
        and (info["size"] or info == book([]))
    )
    require(all(isinstance(payload[k], dict) for k in ("maps", "helpers")))
    refs = {m: {} for m in payload["maps"]}
    for site in sites:
        if site["caller"] in refs:
            refs[site["caller"]][site["offset"]] = site["callee"]
    for method, pattern in payload["maps"].items():
        require(
            method in returns
            and method.endswith(":()Ljava/util/Map;")
            and "static" not in methods[method]
            and "gap" in returns[method]
        )
        verify_map(pattern, info["size"], facts.get(method, []), refs[method])
    for method, tokens in payload["helpers"].items():
        require(
            method in returns
            and "static" in methods[method]
            and re.search(r":\([IZ]{1,16}\)Ljava/lang/String;$", method)
            and helper(returns[method].get("root", {}))
            and isinstance(tokens, list)
            and 1 <= len(tokens) <= 32
        )
        positions = {
            n["offset"]
            for n in walk(returns[method]["root"])
            if n["op"] == "opaque_string"
        }
        require([verify_token(t, info["size"]) for t in tokens] == sorted(positions))


def link(payload, slices):
    """Build the same expression vocabulary as the return slicer after validation."""
    result = deepcopy(slices)

    def code(t):
        if t["index"] is None:
            return node("opaque_string", t["offset"])
        return dict(
            node("state_code", t["offset"], value=t["index"]),
            book=payload["book"]["revision"],
        )

    for method, pattern in payload["maps"].items():
        selected = code(pattern["fallback"])
        for part in reversed(pattern["cases"]):
            row = node("row_column", part["read"], value=part["column"])
            at = part["invoke"]
            if "token" in part:
                # An equality-to-zero test on the result of String.equals means different text.
                kind = "text_differs" if part["test"] == "eq" else "text_equals"
                condition = node(kind, at, code(part["token"]), row)
            else:
                bound = node(
                    "literal", part.get("constant", part["jump"]), value=part["limit"]
                )
                condition = node(
                    part["test"], part["jump"], node("parse_int", at, row), bound
                )
            selected = node(
                "choose", part["jump"], condition, code(part["result"]), selected
            )
        source = node("call", 12, node("field", 9, node("this", 0)))
        key = node("row_column", pattern["read"], value=pattern["key"])
        update = node("set_sorted", pattern["put"], source, key, selected)
        result[method] = dict(root=node("return_value", pattern["result"], update))
    for method, tokens in payload["helpers"].items():
        mapping = {t["offset"]: t for t in tokens}
        for n in walk(result[method]["root"]):
            if n["op"] == "opaque_string":
                n.update(code(mapping[n["offset"]]))
    return result


def verify_report(report):
    """Validate code indices and the direction of the witnessed row decisions."""
    evidence = report.get("states")
    if evidence is not None:
        require(set(evidence) == {"schema", "book"} and evidence["schema"] == SCHEMA)
        info = evidence["book"]
        require(
            set(info) == {"size", "revision"}
            and integer(info["size"], 0, 128)
            and re.fullmatch("[a-f0-9]{64}", info["revision"])
            and (info["size"] or info == book([]))
        )
    for method, item in report.get("returns", {}).items():
        if "root" not in item:
            continue
        positions = {}
        for n in walk(item["root"]):
            if n["op"] not in (
                "state_code",
                "set_sorted",
                "text_equals",
                "text_differs",
            ):
                continue
            require(evidence is not None)
            if n["op"] == "state_code":
                index = n["value"]
                require(
                    set(n) == {"op", "offset", "book", "value"}
                    and n["book"] == info["revision"]
                    and integer(index, 0, info["size"] - 1)
                    and positions.setdefault(n["offset"], index) == index
                )
            if n["op"] != "set_sorted":
                continue
            call, key, branch = n["children"]
            require(
                method.endswith(":()Ljava/util/Map;")
                and item["root"]["op"] == "return_value"
                and item["root"]["children"] == [n]
                and call["op"] == "call"
                and call["callee"].endswith(":" + LIST_DESC)
                and key["op"] == "row_column"
            )
            facts = report["facts"][method]
            count = 0
            while branch["op"] == "choose":
                test, yes, no = branch["children"]
                require(yes["op"] in {"state_code", "opaque_string"})
                name = test["op"]
                if name in ("text_equals", "text_differs"):
                    token, field = test["children"]
                    require(token["op"] in {"state_code", "opaque_string"})
                    jump = "eq" if name == "text_equals" else "ne"
                else:
                    require(name in INVERSE)
                    parsed, bound = test["children"]
                    require(parsed["op"] == "parse_int" and bound["op"] == "literal")
                    field = parsed["children"][0]
                    require(
                        bound["value"] == 0
                        and bound["offset"] == branch["offset"]
                        or [bound["offset"], "constant", str(bound["value"])] in facts
                    )
                    jump = INVERSE[name]
                require(
                    field["op"] == "row_column"
                    and [field["offset"], "operation", "array_read"] in facts
                    and any(
                        i == branch["offset"]
                        and kind == "jump"
                        and value.startswith(jump + ":")
                        for i, kind, value in facts
                    )
                )
                count += 1
                branch = no
            require(
                1 <= count <= LIMIT and branch["op"] in {"state_code", "opaque_string"}
            )
