"""Turn only the fixed synthetic JVM experiment into versioned inference evidence."""

import argparse
from collections import defaultdict
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from analyzer import grounding, metrics, runtime_evidence, semantic
from analyzer.contextual import digest
from analyzer.field import encode
from workbench.observations import consistent
from workbench.step_checks import KINDS
from .fixture import ENTRIES, Fixture, check, state_eval
from .run import controls, synthetic


def minimize(name, unit, cases, *, early_day=False):
    """Keep equality within one parameter / read path / result, never the values."""
    groups = defaultdict(dict)

    def classify(k, value):
        return groups[k].setdefault(value, len(groups[k]))

    trials = []
    planned = list(controls(name))
    if early_day and name == "channels":
        planned.append(("before_start", (4, "A", "B"), {}))
    for (label, params, changes), c in zip(planned, cases, strict=True):
        inputs = dict(state_eval.FIXTURE, **changes)
        check(
            c["case"] == label
            and c["params"] == list(params)
            and c["status"] == "match"
            and all(a["matched"] is True for a in c["arguments"])
            and all(b["verified"] is not False for b in c["branches"]),
            "unmatched synthetic trial",
        )
        trials.append(
            dict(
                params=[classify(i, p) for i, p in enumerate(params)],
                reads=[
                    [r["path"], r["rows"], classify(tuple(r["path"]), inputs[r["key"]])]
                    for r in c["reads"]
                ],
                result=classify("return", c["synthetic_result"])
                if c["outcome"] == "returned"
                else None,
                outcome=c["outcome"],
                branches=[
                    [
                        unit["evidence_methods"].index(b["method"]),
                        b["offset"],
                        b["jumped"],
                        b["fell_through"],
                    ]
                    for b in c["branches"]
                    if b["verified"] is True
                ],
                callbacks=[
                    [cb["offset"], cb["calls"], cb["returns"]] for cb in c["callbacks"]
                ],
                arguments=[
                    [a["call"], a["parameter"], a["group"]] for a in c["arguments"]
                ],
                steps=[
                    [
                        unit["evidence_methods"].index(t["method"]),
                        t["offset"],
                        t["kind"],
                        t["observed_count"],
                    ]
                    for t in c["comparisons"]
                    if t["kind"] in KINDS and t["match"] is True
                ],
                path_checked=c["path_matches"] is True,
            )
        )
    return trials


def project(env, records, *, early_day=False):
    report, catalog, inputs = env.report, env.catalog, env.inputs
    verified = metrics.verify(report, catalog, inputs)
    revision = digest(verified)
    names = {entry: name for name, entry in ENTRIES.items()}
    by_entry = {r["entry"]: r for r in records}
    check(
        len(records) == len(names) and names.keys() == by_entry.keys(),
        "incomplete trials",
    )
    logic = {u["logic"]["entry"]: u["logic"] for u in env.program["units"]}
    units = []
    for unit in report["units"]:
        entry = unit["entry"]
        item = by_entry[entry]
        check(
            item["source"] == {"kind": "synthetic"}
            and "operator" not in item
            and item["observer"] == env.instrumentation
            and consistent(
                item, report, unit, logic[entry], dict(verified, revision=revision)
            ),
            "requires same-version synthetic observations",
        )
        units.append(minimize(names[entry], unit, item["cases"], early_day=early_day))
    value = dict(
        schema=runtime_evidence.SCHEMA,
        source="synthetic",
        report=env.revision,
        package=report["package_sha256"],
        observer=env.instrumentation,
        check=revision,
        executable=False,
        production_verified=False,
        units=units,
    )
    data = semantic.contextual_data(report, "", True)
    metrics.attach(report, catalog, inputs, data)
    grounding.prepare(report, data, catalog, inputs)
    runtime_evidence.attach(report, catalog, inputs, data, value, digest(value), True)
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    out = args.out.resolve()
    if (
        out.is_relative_to(Path(__file__).resolve().parents[2])
        or args.out.is_symlink()
        or out.exists()
    ):
        parser.error("use a new private directory outside the repository")
    with TemporaryDirectory() as tmp:
        env = Fixture(Path(tmp))
        records = list(synthetic(dict.fromkeys((5, 6, 7), env), group_arguments=True))
        summary = project(env, records)
        out.mkdir(parents=True, mode=0o700)
        (out / "scan.json").write_bytes((env.root / "states.json").read_bytes())
        for filename, payload in (
            ("report", env.report),
            ("catalog", env.catalog),
            ("row-contract", env.inputs["rows"]),
            ("metric-dictionary", env.inputs["dictionary"]),
            ("observations", records),
            ("runtime", summary),
        ):
            (out / (filename + ".json")).write_bytes(encode(payload))
        cases = [c for group in summary["units"] for c in group]
        print(
            "masked synthetic trials",
            len(cases),
            "with path comparisons",
            sum(c["path_checked"] for c in cases),
        )
        print("REPORT", env.revision, "RUNTIME_SHA", digest(summary))


if __name__ == "__main__":
    main()
