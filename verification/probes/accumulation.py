"""Rebuild the fixed synthetic application and compare incremental IR with the baseline."""

import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer.logic_evidence import Evidence, counts
from .fixture import Fixture
from .guard import check
from .ir_review import review
from collections import Counter
from .hints import project
from .run import synthetic, run, state_eval, ENTRIES


def exercise(env, trial, records):
    def fresh():
        return Evidence(env.report, env.catalog, env.inputs)

    revision = digest(trial)
    ledger = fresh()
    refs = ledger.validate(trial, revision)
    before = ledger.snapshot()
    static = digest([u["logic"] for u in before["units"]])
    rounds = [counts(before)]
    for j in range(max(r[1] for r in refs) + 1):
        ledger.add(trial, revision, [r for r in refs if r[1] == j])
        snap = ledger.snapshot()
        check(
            digest([u["logic"] for u in snap["units"]]) == static, "static IR changed"
        )
        now = counts(snap)
        check(now["directions"] >= rounds[-1]["directions"], "lost observed direction")
        rounds.append(now)
    other = fresh()
    for group in (refs[1::2], refs[::2], refs):
        other.add(trial, revision, group)
    check(other.snapshot() == snap, "order or duplicate changed accumulated IR")
    gaps = []
    for i, u in enumerate(snap["units"]):
        for c in u["logic"]["clauses"]:
            if c["id"] in u["branches"]:
                missing = [k for k, v in u["branches"][c["id"]].items() if not v]
                if missing:
                    gaps.append(
                        dict(
                            unit=i,
                            clause=c["id"],
                            offset=c["source"]["offset"],
                            missing=missing,
                        )
                    )
    check(len(gaps) == 1, "reassess remaining synthetic coverage")
    i = gaps[0]["unit"]
    entry = env.report["units"][i]["entry"]
    check(entry == ENTRIES["channels"] and gaps[0]["offset"] == 69, "unexpected target")
    extension = deepcopy(records)
    row = next(x for x in extension if x["entry"] == entry)
    args = (4, "A", "B")
    result = run(env, "channels", dict(state_eval.FIXTURE), args, synthetic=True)
    row["cases"].append(dict(case="before_start", params=list(args), **result))
    augmented = project(env, extension, early_day=True)
    new = digest(augmented)
    extra = [r for r in ledger.validate(augmented, new) if r[:2] == (i, 3)]
    ledger.add(augmented, new, extra)
    other.add(augmented, new, extra)
    after = ledger.snapshot()
    check(
        other.snapshot() == after
        and counts(after)["directions"] == 26
        and counts(after)["samples"] == 33
        and digest([u["logic"] for u in after["units"]]) == static,
        "targeted observation failed",
    )

    def assess(inputs, snapshot):
        return review(env.report, env.catalog, inputs, snapshot)

    initial = assess(env.inputs, before)
    final = assess(env.inputs, after)

    def without_coverage(rows):
        return [
            {k: v for k, v in row.items() if k != "witnessed_directions"}
            for row in rows
        ]

    check(
        without_coverage(initial) == without_coverage(final),
        "unexpected change in static review",
    )
    plain = assess(None, Evidence(env.report, env.catalog, None).snapshot())
    check(
        [r["structure"] for r in plain] == [r["structure"] for r in final],
        "field labels changed computation",
    )
    return dict(
        structure=Counter(r["structure"] for r in plain),
        with_contract=Counter(r["floor"] for r in initial),
        catalog_only=Counter(r["floor"] for r in plain),
        review_digest=digest(final),
        review=[
            dict(
                unit=i,
                grade=r["floor"],
                structure=r["structure"],
                field_basis=r["field_basis"],
                catalog_only_basis=plain[i]["field_basis"],
                reasons=r["reasons"],
                directions=r["witnessed_directions"],
            )
            for i, r in enumerate(final)
        ],
        followup=counts(after),
        followup_digest=digest(after),
        static=static,
        trial=revision,
        cumulative=digest(snap),
        rounds=rounds,
        missing=gaps,
        synthetic=True,
        executable=False,
    )


def main():
    with TemporaryDirectory() as tmp:
        env = Fixture(Path(tmp))
        records = list(synthetic(dict.fromkeys((5, 6, 7), env), group_arguments=True))
        print(
            json.dumps(
                exercise(env, project(env, records), records),
                indent=2,
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
