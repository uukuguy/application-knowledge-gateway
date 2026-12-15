"""Six evidence dimensions over frozen GOAS IR. No model calls or grade changes."""

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from akg.knowledge import digest
from analyzer.field import encode
from analyzer.logic import derive
from verification.national.site_review import read, requests
from .fixture import Fixture, ENTRIES, state_eval
from .guard import check
from .observe import guard_sites, run

AXES = ("输入来源", "对象与字段", "计算", "分支例外", "下层依赖", "输出粒度")


def gate_tests(env):
    entry = ENTRIES["heavy"]
    checks = []
    for label, value, outcome in (
        ("absent", "", "guard"),
        ("zero", "A,0", "guard"),
        ("negative", "A,-1", "guard"),
        ("equal", "A,100", "returned"),
        ("below", "A,101", "returned"),
    ):
        result = run(
            env,
            "heavy",
            dict(state_eval.FIXTURE, lines="A,110,-90", ratings=value),
            synthetic=True,
        )
        check(
            result["status"] == "match" and result["outcome"] == outcome,
            "guard control failed",
        )
        branches = [
            [r["offset"], r["jumped"], r["fell_through"]]
            for r in result["branches"]
            if r["verified"] is True and r["method"] == entry
        ]
        checks.append(dict(case=label, outcome=outcome, branches=branches))
    null, positive = guard_sites(env.report, entry)
    (threshold,) = [
        x["offset"] for x in env.report["operand_sources"] if x["method"] == entry
    ]
    expected = [
        [[null, 1, 0]],
        [[null, 0, 1], [positive, 0, 1]],
        [[null, 0, 1], [positive, 0, 1]],
        [[null, 0, 1], [positive, 1, 0], [threshold, 0, 1]],
        [[null, 0, 1], [positive, 1, 0], [threshold, 1, 0]],
    ]
    check(
        [x["branches"] for x in checks] == expected,
        "unexpected guard or threshold path",
    )
    return checks


def direction_count(rows):
    return sum(int(bool(x[side])) for x in rows for side in ("jump", "fall"))


def branch_evidence(report, unit, ir, cases, extra):
    sites = {}

    def add(method, pc, kind, clause):
        check((method, pc) not in sites, "ambiguous branch")
        sites[method, pc] = dict(
            method=method, offset=pc, kind=kind, clause=clause, jump=0, fall=0
        )

    for c in ir["clauses"]:
        m = c["source"]["method"]
        pc = c["source"]["offset"]
        if c["kind"] in ("branch", "predicate", "repair"):
            add(m, pc, c["kind"], c["id"])
        if c["kind"] == "operand" and c["value"]["guarded"]:
            missing, positive = guard_sites(report, m)
            check(
                any(p == pc and k == "scaled_skip" for p, k, _ in report["facts"][m]),
                "missing threshold",
            )
            for offset, kind in (
                (missing, "null"),
                (positive, "positive"),
                (pc, "scaled_skip"),
            ):
                add(m, offset, kind, c["id"])
    for case in cases:
        for mid, pc, j, f in case["branches"]:
            key = unit["evidence_methods"][mid], pc
            if key in sites:
                sites[key]["jump"] += j
                sites[key]["fall"] += f
    before = [dict(x) for x in sites.values()]
    for case in extra:
        for pc, j, f in case["branches"]:
            key = unit["entry"], pc
            check(key in sites, "unexpected guard site")
            sites[key]["jump"] += j
            sites[key]["fall"] += f
    return dict(
        static_sites=len(sites),
        baseline=before,
        combined=list(sites.values()),
        extra=extra,
    )


def evaluate(root, work, extra):
    report, trial, snapshot = (
        read(root / "goas" / (n + ".json")) for n in ("report", "trial", "snapshot")
    )
    original = [u["logic"] for u in snapshot["units"]]
    check(original == [x["logic"] for x in derive(report)["units"]], "IR drift")
    receipt = read(work / "site.json")
    request = requests(report, receipt["catalog"])
    runs = read(root / "model-comparison.json")["runs"]
    result = []
    for i, (unit, stored, cases, item) in enumerate(
        zip(
            report["units"],
            snapshot["units"],
            trial["units"],
            request["items"],
            strict=True,
        )
    ):
        ir = stored["logic"]
        check(
            item["id"] == i
            and unit["entry"] == ir["entry"]
            and cases == [x["observation"] for x in stored["samples"]],
            "misaligned evidence",
        )
        clauses = ir["clauses"]

        def select(*kinds):
            return [c for c in clauses if c["kind"] in kinds]

        entry = unit["entry"]
        branches = branch_evidence(
            report, unit, ir, cases, extra if entry == ENTRIES["heavy"] else []
        )
        candidates = [h for h in receipt["bus_evidence"] if i in h["consumers"]]
        fields = item["evidence"]["checked_fields"]
        dims = [
            dict(
                parameters=ir["parameters"],
                access=select("access"),
                reads=[h["site"] for h in candidates],
                via=item["consumes"],
            ),
            dict(
                checked_fields=fields,
                candidates=[
                    dict(
                        site=h["site"],
                        term=h.get("term"),
                        metrics=[m["name"] for m in h.get("metrics", [])],
                    )
                    for h in candidates
                ],
            ),
            dict(
                clauses=select("return", "helper", "function", "operand"),
                return_gap=item["evidence"]["return_gap"],
            ),
            dict(**branches, outcomes=dict(Counter(c["outcome"] for c in cases))),
            dict(
                dependencies=ir["dependencies"],
                dispatch=unit["possible_implementations"],
                consumers=[x["id"] for x in request["items"] if i in x["consumes"]],
            ),
            dict(
                result=ir["result"],
                expression=[c["text"] for c in select("return")],
                scope=ir["scope"],
            ),
        ]
        reviews = {}
        for key, a in runs.items():
            stages = {}
            for stage in ("static", "supplement"):
                (row,) = [
                    r for r in a["stages"][stage]["response"]["items"] if r["id"] == i
                ]
                stages[stage] = dict(
                    grade=row["grade"],
                    axes=dict(zip(AXES, row["axes"], strict=True)),
                    gap=row["gap"],
                    field_review=row["axes"][1] == "已定位" and not fields,
                )
            reviews[key] = dict(audit=digest(a["stages"]), **stages)
        result.append(
            dict(
                entry=entry,
                ir=digest(ir),
                gaps=ir["gaps"],
                conflicts=stored["conflicts"],
                evidence=dict(zip(AXES, dims, strict=True)),
                reviews=reviews,
            )
        )
    return dict(
        report=digest(report),
        static=digest(original),
        trial=digest(trial),
        snapshot=digest(snapshot),
        units=result,
        executable=False,
        production_verified=False,
    )


def main(root, work):
    with TemporaryDirectory() as d:
        env = Fixture(Path(d))
        check(
            env.revision == digest(read(root / "goas/report.json")),
            "fixture revision changed",
        )
        extra = gate_tests(env)
        data = evaluate(root, work, extra)
        data["observer"] = env.instrumentation
    with (work / "logic-completeness.json").open("xb") as stream:
        stream.write(encode(data))
    rows = [r["evidence"]["分支例外"] for r in data["units"]]
    print(
        "Logic IR",
        len(rows),
        "entries",
        data["static"][:12],
        "synthetic witnessed directions",
        sum(direction_count(r["baseline"]) for r in rows),
        "->",
        sum(direction_count(r["combined"]) for r in rows),
        "of",
        2 * sum(r["static_sites"] for r in rows),
        digest(data)[:12],
    )
