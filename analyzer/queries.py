"""Opt-in projection of constant parameterized SELECTs. No SQL is executed or exported."""

from hashlib import sha256
import json
import re

from .returns import parameters, walk

NAME = r"[A-Za-z_][A-Za-z0-9_]{0,62}"
PORT = re.compile(
    r"[\w$/]+\.[\w$]+:\(Ljava/lang/String;(?:I|Ljava/lang/String;){1,12}\)Ljava/lang/String;"
)
OPERATORS = {
    "=": "eq",
    "<>": "ne",
    "!=": "ne",
    ">": "gt",
    "<": "lt",
    ">=": "ge",
    "<=": "le",
}
GAPS = {
    "no_value_path",
    "nonconstant_query",
    "unsupported_query",
    "not_allowlisted",
    "bind_count",
    "ambiguous_value",
}


def require(ok):
    if not ok:
        raise ValueError("invalid query evidence or policy")


def names(items, pattern=NAME, limit=64):
    require(
        isinstance(items, list)
        and 0 < len(items) <= limit
        and all(isinstance(v, str) and re.fullmatch(pattern, v) for v in items)
        and len(items) == len(set(items))
    )


def shape(text, allowed, count):
    """Only an approved table, ordered columns and a conjunction of bound predicates."""
    if not text or len(text) > 4096 or not text.isascii():
        return dict(gap="unsupported_query")
    match = re.fullmatch(
        rf" *SELECT +({NAME}(?: *, *{NAME}){{0,31}}) +FROM +({NAME}) +WHERE +(.+?) *",
        text,
        re.I | re.ASCII,
    )
    if not match:
        return dict(gap="unsupported_query")
    fields = re.split(r" *, *", match[1])
    predicates = []
    for term in re.split(" +AND +", match[3], flags=re.I | re.ASCII):
        part = re.fullmatch(rf"({NAME}) *(<>|!=|>=|<=|=|<|>) *\?", term)
        if not part:
            return dict(gap="unsupported_query")
        predicates.append(dict(column=part[1], op=OPERATORS[part[2]]))
    if len(predicates) != count:
        return dict(gap="bind_count")
    if len(set(fields)) != len(fields):
        return dict(gap="unsupported_query")
    table = match[2]
    if not set(fields + [p["column"] for p in predicates]) <= allowed.get(table, set()):
        return dict(gap="not_allowlisted")
    return dict(table=table, columns=fields, predicates=predicates)


def arguments(root, offset):
    """A value at one instruction can have multiple reaching definitions."""
    if not root:
        return
    seen = None
    for node in walk(root):
        if node.get("offset") != offset or node["op"] not in ("call", "static_call"):
            continue
        args = node.get("children", [])[int(node["op"] == "call") :]
        if seen is not None and args != seen:
            return False
        seen = args
    return seen


class QueryScan:
    def __init__(self, policy):
        require(
            isinstance(policy, dict)
            and set(policy) == {"schema", "ports", "tables"}
            and policy["schema"] == "akg.query-policy/1"
        )
        names(policy["ports"], PORT, 32)
        tables = policy["tables"]
        require(isinstance(tables, dict))
        names(list(tables), limit=128)
        for columns in tables.values():
            names(columns, limit=256)
        self.tables = {k: set(v) for k, v in tables.items()}
        self.ports = set(policy["ports"])
        self.rows = []
        self.digest = sha256(
            json.dumps(policy, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    def inspect(self, method, block, refs, expression):
        relevant = [(i, t) for i, t in refs.items() if t in self.ports]
        if not relevant:
            return
        strings = {
            int(i): v
            for i, v in re.findall(
                r"^\s*(\d+):\s+ldc(?:_w)?\s+#[0-9]+\s+// String ([^\n]*)", block, re.M
            )
        }
        for offset, target in relevant:
            args = arguments(expression.get("root"), offset)
            evidence = dict(method=method, offset=offset)
            if args is False:
                evidence["gap"] = "ambiguous_value"
            elif not args:
                evidence["gap"] = "no_value_path"
            elif args[0]["op"] != "opaque_string" or args[0]["offset"] not in strings:
                evidence["gap"] = "nonconstant_query"
            else:
                evidence.update(
                    shape(
                        strings[args[0]["offset"]],
                        self.tables,
                        len(parameters(target)) - 1,
                    )
                )
                if "gap" not in evidence:
                    evidence["literal"] = args[0]["offset"]
            self.rows.append(evidence)

    def report(self, sites):
        ports = sorted(self.ports.intersection(s["callee"] for s in sites))
        if not ports:
            raise ValueError("no configured query port observed")
        return dict(policy=self.digest, ports=ports, observations=self.rows)


def validate(data, sites, expressions):
    require(
        isinstance(data, dict)
        and set(data) == {"policy", "ports", "observations"}
        and isinstance(data["policy"], str)
        and re.fullmatch("[0-9a-f]{64}", data["policy"])
    )
    names(data["ports"], PORT, 32)
    ports = set(data["ports"])
    refs = {
        (s["caller"], s["offset"]): s["callee"] for s in sites if s["callee"] in ports
    }
    require(set(refs.values()) == ports and isinstance(data["observations"], list))
    for item in data["observations"]:
        require(
            isinstance(item, dict)
            and type(item.get("offset")) is int
            and isinstance(item.get("method"), str)
        )
        method, at = item["method"], item["offset"]
        target = refs.pop((method, at), None)
        require(target)
        if "gap" in item:
            require(set(item) == {"method", "offset", "gap"} and item["gap"] in GAPS)
            continue
        require(
            set(item)
            == {"method", "offset", "table", "columns", "predicates", "literal"}
        )
        names([item["table"]])
        names(item["columns"], limit=32)
        args = arguments(expressions[method].get("root"), at)
        require(
            args
            and args[0]["op"] == "opaque_string"
            and type(item["literal"]) is int
            and args[0]["offset"] == item["literal"] < at
            and isinstance(item["predicates"], list)
            and len(item["predicates"]) == len(parameters(target)) - 1
        )
        for p in item["predicates"]:
            require(
                isinstance(p, dict)
                and set(p) == {"column", "op"}
                and p["op"] in OPERATORS.values()
            )
            names([p["column"]])
    require(not refs)
