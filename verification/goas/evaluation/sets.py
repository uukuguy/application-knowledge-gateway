"""Controlled input and execution for the AKG synthetic Java fixtures only."""

from hashlib import sha256
import json
import os
import re
import subprocess
import sys
from zipfile import ZipFile, ZipInfo

from analyzer.discover import identify
from analyzer.logic import derive
from analyzer.receive import unpack
from .verify import BUILD, ROOT, TARGET, compile_to, MODULES
from .returns import FIXTURE, signed

ENTRY = "goas/Analysis.channels:(ILjava/lang/String;Ljava/lang/String;)Ljava/util/Set;"
HELPER = "goas/Rules.active:(Ljava/util/List;ILjava/lang/String;Ljava/lang/String;)Ljava/util/Set;"
POINTS = [
    (day, left, right)
    for day in (0, 1, 4, 5, 6, 8, 9, 10)
    for left, right in (("A", "B"), ("B", "A"), ("A", "C"))
]
EXTRA = dict(
    history="P,A,B,1,6;P,A,B,1,6;D,A,B,1,6;M,A,B,1,6;U,A,B,1,6",
    lines="P;P;Z",
    dc="D;P",
    members="M;P;D",
)
BOUNDARIES = (
    EXTRA,
    dict(EXTRA, history=""),
    dict(EXTRA, members=""),
    dict(EXTRA, history="P,A,B,x,9"),
    dict(EXTRA, history="P,B,A,x,9"),
    dict(EXTRA, history="P,A,B,1"),
    dict(EXTRA, history="P,A,B,6"),
    dict(EXTRA, history="P,A,B,2147483648,9"),
)
CHANGES = {
    "base": None,
    "exclusive": ("domain", "parseInt(r[3]) <= day", "parseInt(r[3]) < day"),
    "inclusive": (
        "domain",
        "day < Integer.parseInt(r[4])",
        "day <= Integer.parseInt(r[4])",
    ),
    "reverse": (
        "service",
        "repo.history(), day, from, to",
        "repo.history(), day, to, from",
    ),
    "exclude": (
        "service",
        "if (valid.contains(row[0]))",
        "if (!valid.contains(row[0]))",
    ),
}


def contracts(folder=ROOT / "sets"):
    def read(name):
        return json.loads((folder / name).read_text())

    return read("catalog.json"), dict(
        rows=read("row-contract.json"), dictionary=read("metric-dictionary.json")
    )


def jars(folder, change=None):
    """Do not accept any additional archive or remote dependency."""
    folder.mkdir(parents=True, exist_ok=True)
    paths = {name: TARGET / f"goas-{name}.jar" for name in MODULES}
    if change:
        module, old, new = change
        cls = MODULES[module]
        src = folder / (cls + ".java")
        text = (ROOT / "source" / src.name).read_text()
        if text.count(old) != 1:
            raise ValueError("non-unique control site")
        src.write_text(text.replace(old, new))
        compile_to(folder, [src], list(paths.values()) + [BUILD / "offline.jar"])
        path = folder / paths[module].name
        with ZipFile(path, "w") as jar:
            for item in sorted((folder / "goas").glob(cls + "*.class")):
                jar.writestr(
                    ZipInfo(item.relative_to(folder).as_posix()), item.read_bytes()
                )
        paths[module] = path
    return paths


def scan(folder, paths, allow=tuple(FIXTURE), *, functions=False, codes=None, loops=False):
    package = folder / ("functions.json" if functions else "collection.json")
    if codes is not None:
        package = folder / "states.json"
    keys = folder / "allowed.txt"
    keys.write_text("".join(key + "\n" for key in sorted(allow)))
    command = [
        sys.executable,
        "-I",
        ROOT.parents[1] / "dist/akg-scan.pyz",
        paths["web"],
        "--functions" if functions else "--collections",
        "--allow-keys",
        keys,
    ]
    if loops:
        command.append("--ordered-rows")
        package = folder / "ordered.json"
    if codes is not None:
        command.append("--states")
        if codes:
            path = folder / "codes.txt"
            path.write_text("\n".join(codes) + "\n")
            command.extend(["--allow-codes", path])
    for key in ("common", "domain", "repository", "service"):
        command.extend(["--dep", paths[key]])
    receipt = subprocess.run(
        [*command, "-o", package], capture_output=True, text=True, check=True
    )
    payload = package.read_bytes()
    sha = sha256(payload).hexdigest()
    if sha not in receipt.stdout:
        raise ValueError("wrong receipt")
    report = identify(
        unpack(payload, sha),
        (ROOT / "anchors.txt").read_text().splitlines(),
        ["dcloud/", "com/alibaba/"],
    )
    report["package_sha256"] = sha
    return report, derive(report, payload, sha)


def reference(folder, paths, rows=FIXTURE, points=POINTS):
    probe = folder / "harness"
    archives = [*paths.values(), BUILD / "offline.jar"]
    if not (probe / "fixture/SetProbe.class").exists():
        compile_to(probe, [ROOT / "evaluation/samples/SetProbe.java"], archives)
    source = folder / "set.properties"
    source.write_text("".join(f"{k}={v}\n" for k, v in rows.items()))
    args = [str(v) for p in points for v in p]
    result = subprocess.run(
        [
            "java",
            "-cp",
            os.pathsep.join(map(str, [probe, *archives])),
            "fixture.SetProbe",
            source,
            *args,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    outputs = result.stdout.splitlines()
    if len(outputs) != len(points):
        raise ValueError("partial synthetic reference")
    return outputs


def reproduce(program, material, rows=FIXTURE, points=POINTS, *, observe=None):
    """Evaluate only the recovered predicates on small, fixed, ASCII fixture records."""
    (ir,) = [u["logic"] for u in program["units"] if u["logic"]["entry"] == ENTRY]
    roots = {
        c["source"]["method"]: c["value"]
        for c in ir["clauses"]
        if c["kind"] in ("return", "helper")
    }
    lookup = {
        s["reader"]: s["key"]
        for s in material["rows"]["sources"]
        if s["encoding"] == "rows"
    }

    def run(params):
        def visit(node, args, current=None):
            def get(n):
                return visit(node["children"][n], args, current)

            op = node["op"]
            if op == "return_value":
                return get(0)
            if op == "parameter":
                return args[node["value"]]
            if op == "row_column":
                return current[node["value"]]
            if op == "call" and node["callee"] in lookup:
                return [
                    s.split(",") for s in rows[lookup[node["callee"]]].split(";") if s
                ]
            if op == "static_call" and node["callee"] in roots:
                nested = [visit(c, args, current) for c in node["children"]]
                return visit(roots[node["callee"]], nested)
            if op == "parse_int":
                s = get(0)
                if not re.fullmatch(r"[+-]?[0-9]+", s) or int(s) != signed(int(s)):
                    raise ArithmeticError
                return int(s)
            if op == "and":
                return all(visit(c, args, current) for c in node["children"])
            if op in ("eq", "ne", "gt", "ge", "lt", "le"):
                a, b = get(0), get(1)
                outcome = {
                    "eq": a == b,
                    "ne": a != b,
                    "lt": a < b,
                    "le": a <= b,
                    "gt": a > b,
                    "ge": a >= b,
                }[op]
                if observe:
                    observe("choice", HELPER, node["offset"], outcome)
                return outcome
            if op == "list_sources":
                return [row for c in node["children"] for row in visit(c, args)]
            if op == "select_keys":
                _, test, identity = node["children"]
                return {
                    visit(identity, args, row)
                    for row in get(0)
                    if visit(test, args, row)
                }
            if op == "merge_keys":
                _, test, projection = node["children"]
                keys = visit(test["children"][0], args)
                if test["op"] not in ("contains", "not_contains"):
                    raise ValueError("unsupported collection predicate")
                return sorted(
                    {
                        visit(projection, args, row)
                        for row in get(0)
                        if (visit(test["children"][1], args, row) in keys)
                        == (test["op"] == "contains")
                    }
                )
            raise ValueError("unsupported collection expression")

        try:
            return ",".join(visit(roots[ENTRY], params))
        except ArithmeticError:
            return "<number>"
        except IndexError:
            return "<index>"

    if ENTRY not in roots:
        raise ValueError("unresolved collection entry")
    return [run(p) for p in points]
