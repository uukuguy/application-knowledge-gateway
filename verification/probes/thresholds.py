"""Exercise automatically derived threshold witnesses on fixed local Java revisions."""

from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer.distill import screen
from analyzer.metrics import verify
from workbench.thresholds import derive, fields
from .fixture import ENTRIES, Fixture, THRESHOLD_CHANGES, check
from .observe import run


def inputs(env, pair, point):
    rows = {}
    for role in ("x", "y"):
        operand = pair[role]
        reader = env.report["calls"][operand["path"][0]]["callee"]
        (source,) = [
            row for row in env.inputs["rows"]["sources"] if row["reader"] == reader
        ]
        cells = ["1"] * len(source["columns"])
        check(
            operand["key"] != operand["column"] and source["key"] not in rows,
            "ambiguous row",
        )
        if role == "y" and point[role] is None:
            rows[source["key"]] = ""
            continue
        cells[operand["key"]] = "K"
        cells[operand["column"]] = str(point[role])
        rows[source["key"]] = ",".join(cells)
    return rows


def candidate(env):
    verified = verify(env.report, env.catalog, env.inputs)
    operands = fields(verified)
    ((entry, plan),) = [
        (u["entry"], decision)
        for u in env.report["units"]
        if (decision := derive(env.report, u, operands))
    ]
    (pair,) = [
        p
        for p in verified["pairs"]
        if p["method"] == entry and p["offset"] == plan["offset"]
    ]
    return entry, plan, pair


def experiment(env):
    entry, plan, pair = candidate(env)
    (name,) = [n for n, method in ENTRIES.items() if method == entry]
    results = []
    for point in plan["cases"]:
        trial = run(env, name, inputs(env, pair, point), synthetic=True)
        (jump,) = [
            b
            for b in trial["branches"]
            if b["method"] == entry and b["offset"] == plan["offset"]
        ]
        check(
            trial["status"] == "match"
            and trial["path_matches"] is True
            and trial["outcome"] == "returned"
            and trial["synthetic_result"] == ("[K]" if point["selected"] else "[]")
            and jump["verified"] is True
            and jump["fell_through"] == int(point["selected"])
            and jump["jumped"] == int(not point["selected"]),
            "JVM result or comparison path differs from generated boundary",
        )
        results.append(
            dict(
                point=digest(point),
                receipt=digest([point, trial]),
                selected=trial["synthetic_result"] == "[K]",
                jumped=bool(jump["jumped"]),
            )
        )
    return dict(
        schema="akg.synthetic-threshold/1",
        report=env.revision,
        observer=env.instrumentation,
        entry=entry,
        plan=digest(plan),
        trials=results,
        executable=False,
        production_verified=False,
    )


def compare():
    identities = set()
    reports = set()
    summaries = []
    for change in (None, *THRESHOLD_CHANGES):
        with TemporaryDirectory() as tmp:
            env = Fixture(Path(tmp), threshold_change=change)
            proof = experiment(env)
            _, plan, _ = candidate(env)
            (op,) = screen(env.report, env.catalog, env.inputs)["candidates"]
            check(
                op["evidence"]["entry"] != proof["entry"],
                "control incorrectly promoted",
            )
            identities.add(op["operator"])
            reports.add(env.revision)
            summaries.append(
                dict(
                    change=change or "base",
                    report=env.revision[:12],
                    proof=digest(proof)[:12],
                    comparison=plan["comparison"],
                    equality=plan["equality"],
                    inclusive=plan["includes_equality"],
                    below=plan["accepts_below_reference"],
                    cases=len(plan["cases"]),
                )
            )
    check(
        len(reports) == len(summaries) and len(identities) == 1,
        "unexpected report or operator count",
    )
    return summaries


if __name__ == "__main__":
    for result in compare():
        print(result)
