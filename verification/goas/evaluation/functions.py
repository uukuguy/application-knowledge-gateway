"""Compare normalized IR to a separate synthetic Java runner. No external inputs."""

import os
import re
import struct
import subprocess

from .returns import FIXTURE, signed
from .verify import BUILD, ROOT, compile_to

ENTRIES = (
    "goas/Analysis.stations:()Ljava/lang/String;",
    "goas/Analysis.circuits:(I)Ljava/lang/String;",
    "goas/Analysis.demand:()Ljava/util/Map;",
)
CASES = (
    (FIXTURE["stations"], FIXTURE["lines"], FIXTURE["loads"], 500),
    ("B,b;A,a;B,b", "A,220;B,110;A,220", "B,100;A,500;B,200", 220),
    ("N,n", "A,220;B,110;A,220", "A,-1;A,5;A,100", 500),
    ("", "", "", 0),
    ("X,", "L,501", "z,0;a,1000", 500),
    (",Y", "L,+110", "R,1;R,10;R,100", 110),
    ("Z,Z", "E,-10;F,-11", "X,2147483647;X,1", -10),
    ("A", "X", "A", 0),
    ("A,B", "X,?", "A,?", 1),
    ("K,K", "X,2147483648", "r,2147483648", 0),
    ("L:1,A;B,T", "X,0;B,1;Y,0", "D,-2147483648;D,-1", 0),
    ("A,1;A,2", "X,1;Y,1", "A,100;A,200;A,-300", 1),
)
VARIANTS = {
    "base": None,
    "order": ('r[0] + ":" + r[1]', 'r[1] + ":" + r[0]'),
    "condition": ("Integer.parseInt(r[1]) == kv", "Integer.parseInt(r[1]) >= kv"),
    "scale": (" / 1000.0", " / 100.0"),
    "max": ("Double::sum", "Double::max"),
}


def reference(folder, paths, cases=CASES):
    probe = folder / "probe"
    archives = [*paths.values(), BUILD / "offline.jar"]
    if not (probe / "fixture/FunctionProbe.class").exists():
        compile_to(probe, [ROOT / "evaluation/samples/FunctionProbe.java"], archives)
    result = subprocess.run(
        [
            "java",
            "-cp",
            os.pathsep.join(map(str, [probe, *archives])),
            "fixture.FunctionProbe",
            *(str(x) for args in cases for x in args),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    rows = result.stdout.splitlines()
    if len(rows) != len(cases) * 3:
        raise ValueError("partial fixture comparison")
    return [tuple(rows[i : i + 3]) for i in range(0, len(rows), 3)]


def reproduce(program, material, cases=CASES, *, observe=None):
    """Interpret the recovered subset on bounded rows in the fixture encoding."""
    roots = {
        clause["source"]["method"]: clause["value"]
        for u in program["units"]
        if u["logic"]["entry"] in ENTRIES
        for clause in u["logic"]["clauses"]
        if clause["kind"] in ("return", "helper")
    }
    sources = {s["reader"]: s["key"] for s in material["rows"]["sources"]}
    if not all(k in roots for k in ENTRIES):
        raise ValueError("unsupported pipeline")

    def run(method, payload, params):
        def visit(n, args, row=None):
            def child(i):
                return visit(n["children"][i], args, row)

            op = n["op"]
            if op == "return_value":
                return child(0)
            if op == "call" and n["callee"] in sources:
                raw = payload[sources[n["callee"]]]
                return [s.split(",") for s in raw.split(";")] if raw else []
            if op == "parameter":
                return args[n["value"]]
            if op == "current_row":
                return row
            if op == "row_column":
                return row[n["value"]]
            if op == "array_index":
                return child(0)[child(1)]
            if op == "literal":
                return n["value"]
            if op == "decimal":
                return float(n["value"])
            if op in ("comma", "colon", "semicolon"):
                return {"comma": ",", "colon": ":", "semicolon": ";"}[op]
            if op == "parse_int":
                s = child(0)
                if not re.fullmatch(r"[+-]?[0-9]+", s) or int(s) != signed(int(s)):
                    raise ArithmeticError
                return int(s)
            if op == "as_double":
                return float(child(0))
            if op == "divide_double":
                return child(0) / child(1)
            if op in ("eq", "ne", "lt", "gt", "ge", "le"):
                a, b = child(0), child(1)
                return {
                    "eq": a == b,
                    "ne": a != b,
                    "lt": a < b,
                    "gt": a > b,
                    "ge": a >= b,
                    "le": a <= b,
                }[op]
            if op == "choose":
                return child(1 if child(0) else 2)
            if op == "callback":
                actual = [visit(c, args, row) for c in n["children"]]
                result = visit(roots[n["callee"]], actual)
                if observe:
                    observe("callback", n["callee"], n["offset"], (actual, result))
                return result
            if op in ("filter_rows", "map_rows"):
                rows = child(0)
                fn = n["children"][1]
                if observe:
                    observe("pipeline", method, n["offset"], (op, fn["offset"]))
                if op == "filter_rows":
                    return [r for r in rows if visit(fn, args, r)]
                return [visit(fn, args, r) for r in rows]
            if op == "concat_text":
                return "".join(visit(c, args, row) for c in n["children"])
            if op == "join_text":
                return child(1).join(child(0))
            if op == "group_sorted":
                groups = {}
                reducer = n["children"][3]["op"]
                for r in child(0):
                    key = visit(n["children"][1], args, r)
                    value = visit(n["children"][2], args, r)
                    incoming = value
                    if key in groups:
                        prior = groups[key]
                        if reducer == "reduce_sum":
                            value = prior + value
                        elif reducer == "reduce_max":
                            value = max(prior, value)
                        elif reducer == "reduce_min":
                            value = min(prior, value)
                        else:
                            raise ValueError("unverified reducer")
                    groups[key] = value
                    if observe:
                        observe("merge", method, n["offset"], (key, incoming, value))
                return ",".join(
                    k
                    + "="
                    + format(int.from_bytes(struct.pack(">d", groups[k]), "big"), "x")
                    for k in sorted(groups)
                )
            raise ValueError("unrecognized synthetic expression")

        try:
            return visit(roots[method], params)
        except ArithmeticError:
            return "<number>"
        except IndexError:
            return "<index>"

    return [
        tuple(
            run(
                method,
                dict(stations=stations, lines=lines, loads=loads),
                [kv] if method == ENTRIES[1] else [],
            )
            for method in ENTRIES
        )
        for stations, lines, loads, kv in cases
    ]
