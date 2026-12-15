"""Compare a bounded pure function with fixed synthetic JVM branches and their IR."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer.distill import predicates
from workbench.scalar_predicate import points, example
from . import akg_scaled_predicate as calculation
from .fixture import ENTRIES, Fixture, PREDICATE_CHANGES, check
from .observe import guard_sites, run
from .thresholds import inputs


def observe(env, candidate, point):
    proof = candidate["evidence"]
    args = {
        "x": int(point["x"]),
        "y": int(point["y"]) if point["y"] is not None else None,
    }
    check(
        point == example(candidate, **args),
        "stale numeric witness or missing error stage",
    )
    (name,) = [n for n, entry in ENTRIES.items() if entry == proof["entry"]]
    sample = inputs(env, proof["sources"], args)
    trial = run(env, name, sample, synthetic=True)
    check(trial["status"] == "match", "original, probe and IR differ")
    compared = [
        b
        for b in trial["branches"]
        if b["method"] == proof["entry"] and b["offset"] == proof["offset"]
    ]
    first, second = guard_sites(env.report, proof["entry"])
    checks = [
        (b["offset"], b["jumped"], b["fell_through"], b["verified"])
        for b in trial["branches"]
        if b["method"] == proof["entry"] and b["offset"] in (first, second)
    ]
    stop = point.get("stop")
    if stop == "reference_range":
        expected = []
    elif stop == "missing":
        expected = [(first, 1, 0, True)]
    else:
        fail = stop == "nonpositive"
        expected = [(first, 0, 1, True), (second, int(not fail), int(fail), True)]
    check(checks == expected, "unexpected reference guard path")
    outcome = point["outcome"]
    selected = point.get("selected")
    if selected is None:
        check(
            not compared
            and trial["outcome"] == outcome
            and trial["synthetic_result"] == f"<{outcome}>",
            "invalid input reached a comparison or took the wrong error path",
        )
    else:
        check(
            trial["outcome"] == "returned"
            and trial["path_matches"] is True
            and trial["synthetic_result"] == ("[K]" if selected else "[]")
            and len(compared) == 1
            and compared[0]["verified"] is True
            and compared[0]["fell_through"] == int(selected)
            and compared[0]["jumped"] == int(not selected),
            "comparison output or branch differs",
        )

    spec = candidate["definition"]
    a, b = spec["factors"]
    try:
        result = calculation.compare_magnitude(
            args["x"], args["y"], a, spec["comparison"], b
        )
    except OverflowError:
        check(outcome == "overflow", "unexpected product overflow")
    except ValueError:
        check(outcome in ("guard", "number"), "unexpected rejected argument")
    else:
        check(
            outcome == "exact" and result is selected,
            "scalar result or eligibility differs",
        )
    return digest([point, trial])


def experiment(env):
    (candidate,) = predicates(env.report, env.catalog, env.inputs)["candidates"]
    module = sha256(Path(calculation.__file__).read_bytes()).hexdigest()
    trials = [
        dict(
            point=digest([module, candidate["revision"], point]),
            receipt=observe(env, candidate, point),
            selected=point.get("selected"),
            outcome=point["outcome"],
            accepted=point["outcome"] == "exact",
        )
        for point in points(candidate)
    ]
    return candidate, dict(
        schema="akg.predicate-trial/1",
        revision=candidate["revision"],
        observer=env.instrumentation,
        module=module,
        trials=trials,
        executable=False,
        published=False,
    )


def compare():
    results = []
    identities = set()
    for change in (None, *PREDICATE_CHANGES):
        with TemporaryDirectory() as tmp:
            env = Fixture(Path(tmp), threshold_change=change)
            candidate, proof = experiment(env)
            identities.add(candidate["predicate"])
            cases = points(candidate)
            summary = dict(
                change=change or "base",
                report=env.revision,
                candidate=candidate["revision"],
                ratio=candidate["ratio"],
                max_magnitude=candidate["max_magnitude"],
                trials=len(cases),
                outcomes=dict(Counter(c["outcome"] for c in cases)),
                disagreements=sum(
                    c.get("selected") != c.get("unbounded") for c in cases
                ),
                receipt=digest(proof),
            )
            if change is None:
                baseline = candidate
                x = int(candidate["max_magnitude"]) // 2 + 1
            if change in (None, "doubled"):
                test = example(candidate, x, 20)
                summary["same_ratio_control"] = dict(
                    test, receipt=observe(env, candidate, test)
                )
                if change == "doubled":
                    check(
                        candidate["ratio"] == baseline["ratio"]
                        and candidate["roles"] == baseline["roles"]
                        and candidate["definition"]["comparison"]
                        == baseline["definition"]["comparison"]
                        and test["selected"]
                        != results[0]["same_ratio_control"]["selected"],
                        "missing same-ratio counterexample",
                    )
            results.append(summary)
    check(
        len(identities) == len(results), "unsafe merge of different signed comparisons"
    )
    return dict(
        schema="akg.predicate-study/1",
        revisions=results,
        synthetic=True,
        production_verified=False,
        executable=False,
        published=False,
    )


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2, sort_keys=True))
