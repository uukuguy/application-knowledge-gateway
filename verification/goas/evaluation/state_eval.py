"""Interpret a closed subset of normalized clauses on fixed ASCII fixture cases."""

import os
import re
import subprocess

from .returns import FIXTURE, HEAVY, FLOW, MARGIN, BALANCE, RISK, signed
from .verify import BUILD, ROOT, compile_to

STATUS = "goas/Analysis.status:()Ljava/util/Map;"
ENTRIES = (STATUS, HEAVY, FLOW, MARGIN, BALANCE, RISK)
KEYS = ("units", "lines", "ratings", "members", "limit", "energy", "backup")
VARIANTS = {
    "base": None,
    "quality": ("service", '!"ok".equals(r[2])', '"ok".equals(r[2])'),
    "column": ("service", '!"ok".equals(r[2])', '!"ok".equals(r[0])'),
    "threshold": (
        "service",
        "Integer.parseInt(r[1]) > 0",
        "Integer.parseInt(r[1]) >= 0",
    ),
    "codes": ("service", '"RUN" : "STOP"', '"STOP" : "RUN"'),
    "bound": ("domain", "Math.abs(imbalance) > 5", "Math.abs(imbalance) >= 5"),
    "priority": (
        "domain",
        'if (margin < 0) return "RED";\n        if (heavy || Math.abs(imbalance) > 5) return "AMBER";',
        'if (heavy || Math.abs(imbalance) > 5) return "AMBER";\n        if (margin < 0) return "RED";',
    ),
    "signal": ("domain", 'return "GREEN";', 'return "AMBER";'),
}


def examples():
    # Control quality independently from power, and margin independently from balance.
    for raw in (
        FIXTURE["units"],
        "",
        "G,1,ok",
        "G,0,ok",
        "G,-1,ok",
        "G,?,bad",
        "G,?,ok",
        "G,3,OK",
        "G,2,",
        "G,0",
        "G",
        "G,2147483648,ok",
        "G,-2147483648,ok",
        "G,1,ok;G,0,ok",
        "G,0,ok;G,1,ok",
        "G,1,ok;G,?,bad",
        "ok,+3,bad",
        "Z,-3,ok;A,12,ok;P,0,bad",
        "G,2147483647,ok;",
        ",1,ok",
    ):
        yield dict(FIXTURE, units=raw)
    for power in (9, 10):
        for margin in (-1, 0, 1):
            for difference in (-6, -5, 0, 5, 6):
                yield dict(
                    FIXTURE,
                    lines=f"L,110,{power}",
                    ratings="L,11",
                    members="L,1",
                    limit=f"{power + margin},30",
                    energy=f"{difference},0,0",
                )
    for changes in (
        dict(limit=",40"),
        dict(energy="1,,5", backup="-4"),
        dict(energy="-2147483648,0,0"),
        dict(ratings=""),
        dict(ratings="L1,0;L2,1;L3,1"),
        dict(members="X,1"),
        dict(lines="", members=""),
        dict(limit="A,1"),
        dict(limit=""),
        dict(energy="5"),
        dict(lines="L,110,-90", ratings="L,100", members="L,-1", limit="90,0"),
        dict(
            lines="L,110,4;L,220,10",
            ratings="L,20;L,10",
            members="L,-1;L,1",
            limit="0,1",
        ),
        dict(
            lines="L,110,2147483647", ratings="L,2147483647", members="L,2", limit="0,1"
        ),
        dict(lines="L,110,-2147483648", ratings="L,1", members="L,1", limit="0,0"),
    ):
        yield dict(FIXTURE, **changes)


CASES = tuple(examples())


def reference(folder, paths, cases=CASES):
    probe = folder / "state-probe"
    archives = [*paths.values(), BUILD / "offline.jar"]
    compile_to(probe, [ROOT / "evaluation/samples/StateProbe.java"], archives)
    result = subprocess.run(
        [
            "java",
            "-cp",
            os.pathsep.join(map(str, [probe, *archives])),
            "fixture.StateProbe",
            *(row[k] for row in cases for k in KEYS),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    outputs = result.stdout.splitlines()
    if len(outputs) != len(cases) * len(ENTRIES):
        raise ValueError("incomplete state reference")
    return list(zip(*[iter(outputs)] * len(ENTRIES), strict=True))


class Failure(Exception):
    pass


def wrap(v, bits=32):
    if bits == 32:
        return signed(v)
    return (v + 2**63) % 2**64 - 2**63


def integer(text, bits=32):
    if not re.fullmatch("[+-]?[0-9]+", text) or int(text) != wrap(int(text), bits):
        raise Failure("<number>")
    return int(text)


def reproduce(program, material, cases=CASES, *, observe=None, entries=ENTRIES):
    """Execute only the independently recovered IR subset. Never dispatch to code by name."""
    roots = {}
    operands = {}
    for unit in program["units"]:
        if unit["logic"]["entry"] not in ENTRIES:
            continue
        for clause in unit["logic"]["clauses"]:
            method = clause["source"]["method"]
            if clause["kind"] in ("return", "helper"):
                roots[method] = clause["value"]
            if clause["kind"] == "operand":
                data = clause["value"]
                operands.setdefault(method, {})[data["operand"]] = data
    sources = {r["reader"]: r["key"] for r in material["rows"]["sources"]}
    codes = material["dictionary"]["state_codes"]
    if not set(ENTRIES) <= roots.keys():
        raise ValueError("unavailable decision logic")

    def run(payload, entry):
        def rows(method):
            raw = payload[sources[method]].rstrip(";")
            return [s.split(",") for s in raw.split(";")] if raw else []

        def joined(method, expr, depth):
            source = operands[method]
            x, y = source["x"], source["y"]
            lookup = {r[y["key"]]: integer(r[y["column"]]) for r in rows(y["route"][0])}
            select = expr["op"] == "select_set"
            total, selected = 0, set()
            for current in rows(x["route"][0]):
                value = lookup.get(current[x["key"]])
                if observe and y["guarded"]:
                    observe("guard", method, expr["offset"], value)
                if y["guarded"] and (value is None or value <= 0):
                    raise Failure("<guard>")
                if value is None:
                    raise Failure("<null>")
                bits = 64 if select else 32
                env = {"x": integer(current[x["column"]], bits), "y": value}
                update = visit(
                    expr["children"][0],
                    method,
                    depth + 1,
                    row=current,
                    env=env,
                    bits=bits,
                )
                if select:
                    if observe:
                        observe("choice", method, expr["offset"], bool(update))
                    if update:
                        selected.add(
                            visit(expr["children"][1], method, depth + 1, row=current)
                        )
                else:
                    total = signed(
                        total + (update if expr["op"] == "fold_add" else -update)
                    )
                    if observe:
                        observe("fold", method, expr["offset"], (expr["op"], total))
            return sorted(selected) if select else total

        def visit(n, method, depth, params=(), row=None, env=None, bits=32):
            if depth > 64:
                raise ValueError("recursive or oversized expression")

            def child(i):
                return visit(
                    n["children"][i], method, depth + 1, params, row, env, bits
                )

            op = n["op"]
            if op == "return_value":
                return child(0)
            if op == "set_sorted":
                result = {}
                for current in rows(n["children"][0]["callee"]):
                    key = visit(n["children"][1], method, depth + 1, row=current)
                    result[key] = visit(
                        n["children"][2], method, depth + 1, row=current
                    )
                return (
                    "{" + ", ".join(k + "=" + result[k] for k in sorted(result)) + "}"
                )
            if op in ("fold_add", "fold_subtract", "select_set"):
                return joined(method, n, depth)
            if op == "literal":
                return int(n["value"])
            if op == "parameter":
                return params[n["value"]]
            if op == "row_column":
                return row[n["value"]]
            if op == "state_code":
                return codes[n["value"]]
            if op == "choose":
                selected = bool(child(0))
                if observe:
                    observe("choice", method, n["offset"], selected)
                return child(1 if selected else 2)
            if op == "unknown" and env:
                return env[n["value"]]
            if op == "parse_int":
                return integer(child(0))
            if op == "is_empty":
                return len(child(0)) == 0
            if op == "split" and n["children"][1]["op"] == "comma" and child(2) == -1:
                return child(0).split(",")
            if op == "array_index":
                value, i = child(0), child(1)
                if i < 0:
                    raise Failure("<index>")
                return value[i]
            if op == "abs":
                return wrap(abs(child(0)), bits)
            if op in ("add", "subtract", "mul", "multiply"):
                a, b = child(0), child(1)
                return wrap(
                    a + b if op == "add" else a - b if op == "subtract" else a * b, bits
                )
            if op in (
                "text_equals",
                "text_differs",
                "eq",
                "ne",
                "ge",
                "le",
                "gt",
                "lt",
            ):
                a, b = child(0), child(1)
                return dict(
                    text_equals=a == b,
                    text_differs=a != b,
                    eq=a == b,
                    ne=a != b,
                    ge=a >= b,
                    le=a <= b,
                    lt=a < b,
                    gt=a > b,
                )[op]
            if op in ("call", "static_call"):
                key = n["callee"]
                if key in sources:
                    return payload[sources[key]]
                args = tuple(
                    child(i)
                    for i in range(int(op == "call"), len(n.get("children", ())))
                )
                if observe and op == "static_call":
                    observe("arguments", key, n["offset"], args)
                return visit(roots[key], key, depth + 1, args)
            raise ValueError("unsupported or opaque operation: " + op)

        try:
            output = visit(roots[entry], entry, 0)
        except Failure as exc:
            return exc.args[0]
        except IndexError:
            return "<index>"
        return "[" + ", ".join(output) + "]" if type(output) is list else str(output)

    return [tuple(run(payload, entry) for entry in entries) for payload in cases]
