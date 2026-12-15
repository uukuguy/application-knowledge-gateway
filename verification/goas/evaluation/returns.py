"""Independent JVM counterexamples for symbolic scalar returns, synthetic inputs only."""

from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from analyzer import contextual as ctx
from analyzer.discover import identify
from analyzer.receive import unpack
from analyzer.returns import walk
from analyzer.semantic import contextual_data
from workbench.expressions import unit_view
from .lineage import run_fixture, variant
from .verify import BUILD, ROOT, TARGET, check

BASE = TARGET / "goas-service.jar"
MARGIN = "goas/Analysis.margin:()I"
BALANCE = "goas/Analysis.balance:()I"
RISK = "goas/Analysis.risk:()Ljava/lang/String;"
FLOW = "goas/Analysis.flow:()I"
HEAVY = "goas/Analysis.heavy:()Ljava/util/Set;"
CLASSIFY = "goas/Rules.classify:(IZI)Ljava/lang/String;"
INPUT = (ROOT / "fixtures/base.properties").read_text()
FIXTURE = dict(row.split("=", 1) for row in INPUT.splitlines())


def scan(folder, service=BASE):
    path = folder / "scan.json"
    allow = folder / "keys.txt"
    allow.write_text("\n".join(sorted(FIXTURE)) + "\n")
    cmd = [
        sys.executable,
        "-I",
        ROOT.parents[1] / "dist/akg-scan.pyz",
        TARGET / "goas-web.jar",
    ]
    for jar in (
        TARGET / "goas-common.jar",
        TARGET / "goas-domain.jar",
        TARGET / "goas-repository.jar",
        service,
    ):
        cmd.extend(["--dep", jar])
    subprocess.run([*cmd, "--logic", "--allow-keys", allow, "-o", path], check=True)
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    report = identify(
        unpack(raw, digest),
        (ROOT / "anchors.txt").read_text().splitlines(),
        ["dcloud/", "com/alibaba/"],
    )
    report["package_sha256"] = digest
    check(report["executable"], False, "no authority")
    check(len(report["calls"]), 44, "anchored call sites")
    check(len(report["units"]), 10, "unchanged candidates")
    return report


def signed(x):
    return (x + 2**31) % 2**32 - 2**31


def evaluate(tree, values, parameters=()):
    """Deliberately partial oracle for synthetic inputs. No dispatch to target code."""
    op = tree["op"]
    children = tree.get("children", [])

    def read(i):
        return evaluate(children[i], values, parameters)

    if op == "unknown":
        return values[tree["value"]]
    if op == "return_value":
        return read(0)
    if op == "choose":
        return read(1) if read(0) else read(2)
    if op == "call":
        return values[tree["callee"]]
    if op == "parameter":
        return parameters[tree["value"]]
    if op == "literal":
        return tree["value"]
    if op == "opaque_string":
        return ("opaque", tree["offset"])
    if op == "is_empty":
        return len(read(0)) == 0
    if (
        op == "split"
        and children[1]["op"] == "comma"
        and len(children) == 3
        and read(2) == -1
    ):
        return read(0).split(",")
    if op == "array_index":
        array, i = read(0), read(1)
        if not 0 <= i < len(array):
            raise IndexError
        return array[i]
    if op == "parse_int":
        raw = read(0)
        if not re.fullmatch(r"[+-]?[0-9]+", raw) or signed(int(raw)) != int(raw):
            raise ValueError("number format")
        return int(raw)
    if op == "abs":
        return signed(abs(read(0)))
    if op == "negate":
        return signed(-read(0))
    if op == "subtract":
        return signed(read(0) - read(1))
    if op == "add":
        return signed(read(0) + read(1))
    if op == "multiply":
        return signed(read(0) * read(1))
    if op in ("eq", "ne", "lt", "le", "gt", "ge"):
        a, b = read(0), read(1)
        return {
            "eq": a == b,
            "ne": a != b,
            "lt": a < b,
            "le": a <= b,
            "gt": a > b,
            "ge": a >= b,
        }[op]
    raise AssertionError("unsupported synthetic expression " + op)


def indexed_rows(report, inputs, method):
    (binding,) = [b for b in report["operand_sources"] if b["method"] == method]
    x, y = binding["x"], binding["y"]

    def rows(source):
        chain = [report["calls"][i] for i in source["path"]]
        (key,) = [
            v
            for site in chain
            for _, k, v in report["facts"].get(site["caller"], [])
            if k == "string_argument"
        ]
        if not inputs[key]:
            return []
        return [row.split(",") for row in inputs[key].split(";")]

    lookup = {row[y["key"]]: int(row[y["column"]]) for row in rows(y)}
    return x, rows(x), lookup


def selected(report, inputs):
    """Independent signed-long comparison and selected Java set members."""
    root = report["returns"][HEAVY]["root"]["children"][0]
    check(root["op"], "select_set", "set result")
    test, output = root["children"]
    check(output["op"], "row_column", "selected column")
    x, rows, lookup = indexed_rows(report, inputs, HEAVY)

    def wrap(v):
        return (v + 2**63) % 2**64 - 2**63

    def compare(term):
        op = term["op"]
        if op == "literal":
            return int(term["value"])
        if op == "unknown":
            return values[term["value"]]
        args = [compare(v) for v in term["children"]]
        if op == "abs":
            return wrap(abs(args[0]))
        a, b = args
        if op == "mul":
            return wrap(a * b)
        return {
            "gt": a > b,
            "ge": a >= b,
            "lt": a < b,
            "le": a <= b,
            "eq": a == b,
            "ne": a != b,
        }[op]

    result = set()
    for row in rows:
        mapped = lookup.get(row[x["key"]])
        if mapped is None or mapped <= 0:
            raise ValueError("null or non-positive lookup")
        values = {"x": int(row[x["column"]]), "y": mapped}
        if compare(test):
            result.add(row[output["value"]])
    return sorted(result)


def reduction(report, inputs):
    """Read fixture rows by their approved data keys, not the application function names."""
    fold = report["returns"][FLOW]["root"]["children"][0]
    x, rows, lookup = indexed_rows(report, inputs, FLOW)
    total = 0
    for row in rows:
        product = evaluate(
            fold["children"][0],
            {"y": lookup[row[x["key"]]], "x": int(row[x["column"]])},
        )
        if fold["op"] == "fold_subtract":
            total = signed(total - product)
        elif fold["op"] == "fold_add":
            total = signed(total + product)
        else:
            raise AssertionError("unknown reduction")
    return total


def check_scope(report):
    data = contextual_data(report, "", True)
    catalog = ctx.project_catalog(json.loads((ROOT / "catalog.json").read_text()))
    graph = ctx.paths(report)
    ids = {u["entry"]: i for i, u in enumerate(report["units"])}
    for m, i in ids.items():
        request = ctx.context_for(data, graph, [i], catalog, {}, {})
        raw = json.dumps(request)
        if any(
            token in raw
            for token in ("goas/", "Analysis.", "margin()", "RED", "AMBER", "GREEN")
        ):
            raise ValueError("application identity or text in masked inference")
        entry = request["candidates"][0]["entry"]
        check(list(request["return_expressions"]), [entry], "scoped expressions")
        item = request["return_expressions"][entry]
        if m == MARGIN:
            value = item[entry]["value"]
            check(value[0], "subtract", "outer operation")
            check(len(item), 1, "no unrelated branches")
            check(
                request["candidates"][0]["catalog_hits"].get("limit") is not None,
                True,
                "directory link",
            )
        if m == RISK:
            check(len(item), 2, "unanchored decision helper")
        unit = report["units"][i]
        view = unit_view(report, unit, "synthetic")
        own = [
            t
            for t in view["trees"]
            if t["role"] == "entry" and t["kind"] == "return_expression"
        ]
        if m in (MARGIN, BALANCE, RISK):
            check(len(own), 1, "same entry expression in studio")
        if m == MARGIN:
            nodes = list(walk(own[0]["root"]))
            (dep,) = [n for n in nodes if "unit" in n]
            check(dep["unit"], ids[FLOW], "return dependency")
            check(report["calls"][dep["site"]]["callee"], FLOW, "actual flow edge")
            check(
                {tuple(n["path"]) for n in nodes if "path" in n},
                {tuple(next(n["path"] for n in nodes if n.get("path")))},
                "one source",
            )
            (child,) = [t for t in view["trees"] if t["method"] == FLOW]
            check(child["sources"]["x"]["column"], 1, "multiplier")
            check(child["sources"]["y"]["column"], 2, "mapped value")
            check(
                "绝对值(候选 #" in own[0]["formula"], True, "absolute value placement"
            )
            check(own[0]["formula"].startswith("(整数("), True, "signed difference")


def run_cases(folder, report, service, reverse=False):
    trees = report["returns"]
    a, b = trees[MARGIN]["root"]["children"][0]["children"]
    check(
        (a["op"], b["op"]),
        ("abs", "parse_int") if reverse else ("parse_int", "abs"),
        "direction",
    )
    risk = trees[RISK]["root"]["children"][0]
    check(risk["callee"], CLASSIFY, "helper target")
    rows = [
        ({}, 30, 2),
        ({"limit": "70,60", "ratings": "L1,120;L2,120;L3,80", "backup": "5"}, 0, -5),
        ({"limit": ",60", "energy": "90,11,100", "backup": "ignored"}, -10, 1),
        ({"limit": "70,", "members": "L1,-1;L2,1", "backup": "15"}, 0, 5),
        ({"limit": "69,99", "backup": "16"}, -1, 6),
        ({"limit": "100,60", "ratings": "L1,120;L2,120;L3,80", "backup": "5"}, 30, -5),
        ({"limit": "100,60", "ratings": "L1,120;L2,120;L3,80", "backup": "4"}, 30, -6),
        (
            {"limit": "-2147483648,0", "energy": "2147483647,1,0"},
            2147483578,
            -2147483648,
        ),
    ]
    decisions = {}
    for changes, expected, difference in rows:
        inputs = FIXTURE | changes
        props = folder / "case.properties"
        props.write_text("".join(f"{k}={v}\n" for k, v in changes.items()))
        result = run_fixture(service, props)
        check(result.returncode, 0, "synthetic runner")
        outputs = result.stdout.splitlines()
        flow = reduction(report, inputs)
        check(flow, int(outputs[5]), "independent aggregate")
        members = selected(report, inputs)
        check("[" + ", ".join(members) + "]", outputs[4], "independent set selection")
        values = {FLOW: flow, HEAVY: members}
        for key in ("limit", "energy", "backup"):
            values[f"goas/Repository.{key}:()Ljava/lang/String;"] = inputs[key]
        margin = evaluate(trees[MARGIN]["root"], values)
        balance = evaluate(trees[BALANCE]["root"], values)
        check(
            (margin, balance),
            (-expected if reverse else expected, difference),
            "independent expectations",
        )
        check((margin, balance), (int(outputs[7]), int(outputs[8])), "AST and Java")
        values.update({MARGIN: margin, BALANCE: balance})
        args = [evaluate(c, values) for c in risk["children"]]
        label = evaluate(trees[CLASSIFY]["root"], {}, args)
        check(
            decisions.setdefault(label, outputs[9]), outputs[9], "stable opaque result"
        )
    check(len(decisions), 3, "all branches reached")
    check(len(set(decisions.values())), 3, "distinct branches")
    for key, bad, error, exc, m in [
        ("limit", ",", "NumberFormatException", ValueError, MARGIN),
        ("limit", "", "ArrayIndexOutOfBoundsException", IndexError, MARGIN),
        ("limit", "bad,60", "NumberFormatException", ValueError, MARGIN),
        ("backup", "bad", "NumberFormatException", ValueError, BALANCE),
    ]:
        props.write_text(f"{key}={bad}\n")
        result = run_fixture(service, props)
        check(
            result.returncode != 0 and error in result.stderr, True, "JVM failure class"
        )
        values = {FLOW: 70}
        for k in ("limit", "energy", "backup"):
            values[f"goas/Repository.{k}:()Ljava/lang/String;"] = (
                bad if k == key else FIXTURE[k]
            )
        try:
            evaluate(trees[m]["root"], values)
        except exc:
            continue
        raise AssertionError("invalid input silently accepted")


def main():
    out = BUILD / "returns"
    out.mkdir(exist_ok=True)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        report = scan(folder)
        check_scope(report)
        run_cases(folder, report, BASE)
        (out / "scan.json").write_bytes((folder / "scan.json").read_bytes())
        (out / "report.json").write_text(json.dumps(report, indent=2))
        altered = folder / "reversed"
        altered.mkdir()
        left = "Integer.parseInt(limits[0].isEmpty() ? limits[1] : limits[0])"
        right = "Math.abs(flow())"
        service = variant(altered, f"{left} - {right}", f"{right} - {left}")
        changed = scan(altered, service)
        check(
            [u["entry"] for u in changed["units"]],
            [u["entry"] for u in report["units"]],
            "same entries",
        )
        check(
            sorted((s["caller"], s["callee"]) for s in changed["calls"]),
            sorted((s["caller"], s["callee"]) for s in report["calls"]),
            "same endpoints",
        )
        run_cases(altered, changed, service, True)
        (out / "reversed.json").write_text(json.dumps(changed, indent=2))
    print(
        "GOAS v3: 16 B08/B09 pairs + 8 errors, B10 branch partitions agree; B08 30/-10 → -30/10"
    )


if __name__ == "__main__":
    main()
