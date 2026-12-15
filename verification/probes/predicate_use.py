"""Challenge first-hit reduction on an actual synthetic producer/consumer edge."""

from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer.distill import predicates as screen
from workbench import decision_cases, predicate_use

from . import decisions, predicates, thresholds
from .akg_scaled_predicate import compare_magnitude
from .fixture import ENTRIES, Fixture, check, state_eval
from .observe import run


def evaluate(point, operation, *, first_hit):
    """Compare two evaluation orders using the same previously checked scalar."""
    a, b = operation["factors"]
    table = {}
    for key, value in point["refs"]:
        if not -(2**31) <= value < 2**31:
            return "number", None
        table[key] = value
    selected = set()
    for key, actual in point["rows"]:
        reference = table.get(key)
        if reference is None or reference <= 0:
            return "guard", None
        if not -(2**63) <= actual < 2**63:
            return "number", None
        if compare_magnitude(actual, reference, a, operation["comparison"], b):
            selected.add(key)
            if first_hit:
                break
    return "returned", selected


def observe(env, binding, operation, plan, point):
    (producer,) = [n for n, s in ENTRIES.items() if s == binding["producer"]]
    (consumer,) = [n for n, s in ENTRIES.items() if s == binding["consumer"]]
    spec = operation["definition"]
    expected = predicate_use.expected(operation, point)
    outcome, ids = evaluate(point, spec, first_hit=False)
    shortcut, some = evaluate(point, spec, first_hit=True)
    check(
        outcome == expected["producer"]
        and (None if ids is None else bool(ids)) is expected["presence"]
        and ((shortcut, bool(some)) != (outcome, bool(ids)))
        == expected["hidden_failure"],
        "unexpected scalar result or reduction order",
    )
    # These wire fields belong only to this fixed GOAS oracle. Its empty member
    # list makes the first subtraction exact but still exercises parsing of every row.
    batch = dict(
        state_eval.FIXTURE,
        lines=";".join(f"{k},220,{x}" for k, x in point["rows"]),
        ratings=";".join(f"{k},{y}" for k, y in point["refs"]),
        members="",
        limit=f"{point['margin']},0",
        energy=f"{point['last']},0,0",
    )
    source = run(env, producer, batch, synthetic=True)
    groups, choices = {}, []
    target = run(
        env, consumer, batch, synthetic=True, argument_groups=groups, choices=choices
    )
    check(
        source["synthetic_result"]
        == (
            "[" + ", ".join(sorted(ids)) + "]"
            if outcome == "returned"
            else "<" + outcome + ">"
        ),
        "producer result differs from full scan",
    )
    for trial, level, count in (
        (source, "producer", "compared"),
        (target, "consumer", "consumer_compared"),
    ):
        comparisons = [
            b
            for b in trial["branches"]
            if b["method"] == binding["producer"]
            and b["offset"] == operation["evidence"]["offset"]
        ]
        check(
            trial["status"] == "match"
            and trial["outcome"] == expected[level]
            and len(comparisons) <= 1
            and sum(b["jumped"] + b["fell_through"] for b in comparisons)
            == expected[count]
            and all(b["verified"] is True for b in comparisons),
            "unverified producer or caller comparison count",
        )
    # A failure before a predicate, inside it, and in the final argument can
    # all produce an identical parse error. Check the methods actually entered.
    args_in_order = sorted(plan["guards"], key=lambda g: g["parameter"])
    steps = [env.report["calls"][g["site"]]["callee"] for g in args_in_order]
    method = plan["method"]
    visited = {row["method"]: row["calls"] for row in target["methods"]}
    completed = {"before": 1, "producer": 2, "after": 3, "none": 4}[expected["stop"]]
    check(
        len(set(steps)) == len(steps) == 3
        and [visited.get(m, 0) for m in [*steps, method]]
        == [1] * completed + [0] * (4 - completed),
        "unverified stop position in caller",
    )
    path = [[pc, flag] for m, pc, flag in choices if m == method]
    if expected["stop"] == "none":
        args = [point["margin"], int(bool(ids)), point["last"]]
        decision = decision_cases.example(plan["guards"], plan["paths"], args)
        check(
            len(groups) == 3
            and all(
                set(groups[(method, plan["call"], i)]) == {(int, v)}
                for i, v in enumerate(args)
            )
            and path == decision["path"]
            and target["synthetic_result"] == plan["codes"][decision["result"]],
            "wrong helper inputs or short circuit",
        )
    else:
        check(
            not path and not groups and not target["arguments"], "unexpected decision"
        )
    return dict(
        point=digest([binding, point]),
        result=expected,
        receipt=digest([point, source, target, path, shortcut, bool(some)]),
    )


def experiment(env, candidate, proof):
    screened = screen(env.report, env.catalog, env.inputs)
    (binding,) = screened["consumers"]
    name, plan = decisions.candidate(env)
    source, boundary, _ = thresholds.candidate(env)
    check(
        screened["candidates"] == [candidate]
        and binding["comparison"] == proof["revision"] == candidate["revision"]
        and proof["observer"] == env.instrumentation
        and binding["producer"] == source
        and binding["consumer"] == ENTRIES[name]
        and binding["decision"] == digest(plan)
        and binding["parameter"] == 1
        and len(binding["narrower"]) == 1
        and binding["narrower"][0]["parameter"] == 0
        and binding["transform"] == "nonempty",
        "unverified producer or consumer",
    )
    trials = [
        observe(env, binding, candidate, plan, p)
        for p in predicate_use.points(boundary)
    ]
    check(
        any(t["result"]["hidden_failure"] for t in trials),
        "ineffective shortcut control",
    )
    return dict(
        schema="akg.predicate-use/1",
        observer=env.instrumentation,
        binding=digest(binding),
        predicate_trial=digest(proof),
        trials=trials,
        executable=False,
        published=False,
    )


def compare():
    results = []
    for variant in (None, "strict", "reverse"):
        with TemporaryDirectory() as tmp:
            env = Fixture(Path(tmp), threshold_change=variant)
            candidate, proof = predicates.experiment(env)
            use = experiment(env, candidate, proof)
            outcomes = [t["result"] for t in use["trials"]]
            results.append(
                dict(
                    variant=variant or "base",
                    report=env.revision,
                    receipt=digest(use),
                    binding=use["binding"],
                    cases=len(outcomes),
                    stops=dict(Counter(t["stop"] for t in outcomes)),
                    hidden=[t["key"] for t in outcomes if t["hidden_failure"]],
                )
            )
    return dict(
        schema="akg.predicate-use-study/1",
        results=results,
        executable=False,
        published=False,
        production_verified=False,
    )


if __name__ == "__main__":
    print(json.dumps(compare(), sort_keys=True, indent=2))
