"""Vary object identity, presence and a separate scalar on the fixed synthetic JVM."""

from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from workbench.decision_cases import example
from . import decisions, thresholds
from .fixture import ENTRIES, Fixture, check, state_eval
from .observe import run


def experiment(env):
    name, plan = decisions.candidate(env)
    selected, boundary, _ = thresholds.candidate(env)
    (select_name,) = [k for k, v in ENTRIES.items() if v == selected]
    (presence,) = [g for g in plan["guards"] if g["transform"] == "nonempty"]
    (absolute,) = [g for g in plan["guards"] if g["absolute"]]
    check(
        env.report["units"][presence["candidate"]]["entry"] == selected
        and [presence["parameter"], absolute["parameter"]] == [1, 2],
        "different fixture argument roles",
    )
    x, y = boundary["equality"]
    limit = absolute["constant"]
    records, evidence = {}, []
    for keys, mask, value in product(("AB", "XY"), range(4), (limit, limit + 1)):
        payload = dict(
            state_eval.FIXTURE,
            lines=";".join(f"{k},220,{x}" for k in keys),
            members=";".join(f"{k},1" for k in keys),
            ratings=";".join(
                f"{k},{y if mask & (1 << i) else y + 1}" for i, k in enumerate(keys)
            ),
            limit=f"{2 * x + 1},0",
            energy=f"{value},0,0",
        )
        # Observe the actual collection before it becomes a Boolean.
        output = run(env, select_name, payload, synthetic=True)
        ids = [k for i, k in enumerate(keys) if mask & (1 << i)]
        check(
            output["status"] == "match"
            and output["path_matches"] is True
            and output["synthetic_result"] == "[" + ", ".join(ids) + "]",
            "unexpected selected identifiers",
        )
        expected = example(plan["guards"], plan["paths"], [1, int(bool(ids)), value])
        result = decisions.observe_inputs(env, name, plan, expected, payload)
        records[keys, mask, value] = result
        evidence.append(digest([payload, output, result]))
    # Replacing every key consistently, or changing which nonempty subset
    # passed, cannot be seen in these three measured arguments or their path.
    for (_, mask, value), row in records.items():
        other = records["AB", int(bool(mask)), value]
        check(
            row["point"] == other["point"], "unexpected propagation of a key or count"
        )
    changed = sum(
        records[keys, mask, limit]["result"] != records[keys, mask, limit + 1]["result"]
        for keys, mask in product(("AB", "XY"), range(4))
    )
    check(changed == 2, "scalar failed to distinguish the empty-set cases")
    # Breaking the actual keyed joins must fail before the helper is reached.
    errors = []
    for patch, reason in (
        (dict(ratings=f"Q,{y};Y,{y}"), "guard"),
        (dict(members="Q,1;Y,1"), "null"),
    ):
        bad = run(env, name, dict(payload, **patch), synthetic=True)
        check(
            bad["status"] == "match"
            and bad["outcome"] == reason
            and not bad["arguments"]
            and all(b["method"] != plan["method"] for b in bad["branches"]),
            "broken key reached the decision",
        )
        errors.append(reason)
        evidence.append(digest(bad))
    return dict(
        report=env.revision[:12],
        receipt=digest(evidence)[:12],
        paired_calls=len(records),
        distinct_decisions=len({r["point"] for r in records.values()}),
        scalar_changes=changed,
        same_result=8 - changed,
        broken_keys=errors,
        executable=False,
    )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        print(experiment(Fixture(Path(tmp))))
