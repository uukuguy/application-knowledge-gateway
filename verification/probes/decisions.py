"""Check automatically generated decision paths on fixed, synthetic Java code only."""

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer.distill import screen
from analyzer.metrics import verify
from workbench.decision_cases import derive, example
from .fixture import DECISION_CHANGES, ENTRIES, Fixture, check, state_eval
from .observe import run
from .thresholds import candidate as selection


def candidate(env):
    checked = verify(env.report, env.catalog, env.inputs)
    ((entry, plan),) = [
        (u["entry"], decision)
        for u in env.report["units"]
        if (decision := derive(env.report, u, checked))
    ]
    (name,) = [n for n, method in ENTRIES.items() if method == entry]
    return name, plan


def inputs(boundary, arguments):
    # Invert only the checked-in generator. Each upstream value must still be
    # observed at the real helper call in this JVM, including skipped conditions.
    margin, present, balance = arguments
    best = min(
        (case for case in boundary["cases"] if case["selected"] == bool(present)),
        key=lambda case: (abs(case["x"]), -case["x"]),
    )
    power = best["x"]
    return dict(
        state_eval.FIXTURE,
        lines=f"K,220,{power}",
        members="K,1",
        ratings=f"K,{best['y']}",
        limit=f"{margin + abs(power)},0",
        energy=f"{balance},0,0",
    )


def observe(env, name, plan, boundary, point):
    return observe_inputs(env, name, plan, point, inputs(boundary, point["arguments"]))


def observe_inputs(env, name, plan, point, payload):
    groups, choices = {}, []
    trial = run(
        env,
        name,
        payload,
        synthetic=True,
        argument_groups=groups,
        choices=choices,
    )
    method = plan["method"]
    actual = []
    for index in range(len(point["arguments"])):
        ((kind, value),) = groups.pop((method, plan["call"], index))
        check(kind is int, "unexpected helper argument type")
        actual.append(value)
    path = [[pc, flag] for m, pc, flag in choices if m == method]
    check(
        not groups
        and actual == point["arguments"]
        and trial["status"] == "match"
        and trial["path_matches"] is True
        and trial["outcome"] == "returned"
        and trial["synthetic_result"] == plan["codes"][point["result"]]
        and path == point["path"]
        and all(
            b["verified"] is True for b in trial["branches"] if b["method"] == method
        ),
        "decision input, result or ordered comparison path differs",
    )
    return dict(
        arguments=actual,
        path=path,
        result=plan["codes"].index(trial["synthetic_result"]),
        point=digest(point),
        receipt=digest([point, trial, path]),
    )


def experiment(env):
    name, plan = candidate(env)
    _, boundary, _ = selection(env)
    trials = [observe(env, name, plan, boundary, point) for point in plan["cases"]]
    return dict(
        schema="akg.synthetic-decision/1",
        report=env.revision,
        observer=env.instrumentation,
        entry=ENTRIES[name],
        plan=digest(plan),
        trials=trials,
        executable=False,
        production_verified=False,
    )


def sequence(plan, row):
    by_pc = {g["offset"]: g["parameter"] for g in plan["guards"]}
    return [(by_pc[pc], flag) for pc, flag in row["path"]]


def compare():
    versions, operators = set(), set()
    for change in (None, *DECISION_CHANGES):
        with TemporaryDirectory() as tmp:
            env = Fixture(Path(tmp), decision_change=change)
            name, plan = candidate(env)
            proof = experiment(env)
            (op,) = screen(env.report, env.catalog, env.inputs)["candidates"]
            versions.add(env.revision)
            operators.add(op["operator"])
            check(op["evidence"]["entry"] != proof["entry"], "decision promoted")
            measured = {tuple(t["arguments"]): t for t in proof["trials"]}
            if not change:
                baseline, original = plan, measured
            differences = same_code = 0
            _, boundary, _ = selection(env)
            for args, before in original.items():
                current = measured.get(args)
                if not current:
                    point = example(plan["guards"], plan["paths"], args)
                    current = observe(env, name, plan, boundary, point)
                    measured[args] = current
                if (
                    baseline["codes"][before["result"]]
                    != plan["codes"][current["result"]]
                ):
                    differences += 1
                elif sequence(baseline, before) != sequence(plan, current):
                    same_code += 1
            check(not change or differences, "control failed to change a result")
            yield dict(
                change=change or "base",
                report=env.revision[:12],
                proof=digest(proof)[:12],
                generated=len(proof["trials"]),
                executed=len(measured),
                order=[g["parameter"] for g in plan["guards"]],
                path_lengths=dict(Counter(len(t["path"]) for t in proof["trials"])),
                different=differences,
                same_result_different_path=same_code,
            )
    check(
        len(versions) == len(DECISION_CHANGES) + 1 and len(operators) == 1,
        "unexpected revision or operator count",
    )


if __name__ == "__main__":
    for result in compare():
        print(result, flush=True)
