"""Rebuild and compare only the AKG repository's synthetic query fixture."""

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer.logic import derive
from workbench.claims import trial_counts
from verification.synthetic_trials import install, receipt
from .behavior import CASES, TABLES, ir_outputs
from .fixture import ROOT, build, run, scan


def compare_cases(program, namespace, expected, actual):
    suite = digest(
        dict(
            inputs=CASES,
            rows=TABLES,
            reference=sha256((ROOT / "java/Runner.java").read_bytes()).hexdigest(),
        )
    )
    records = []
    for j, unit in enumerate(program["units"]):
        ir = unit["logic"]
        cases = [
            (args, left[j], right[j])
            for args, left, right in zip(CASES, expected, actual, strict=True)
        ]
        records.append(receipt(ir, namespace, "query-ir-v1", suite, cases))
    return records


def observe(namespace):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        build(folder)
        report = scan(folder)
        raw = (folder / "transfer.json").read_bytes()
        program = derive(report, raw, report["package_sha256"])
        records = compare_cases(
            program, namespace, run(folder, CASES), ir_outputs(program)
        )
    return report, program, records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draft-dir", type=Path)
    parser.add_argument("--namespace", default="stock-llm-values")
    args = parser.parse_args()
    report, program, records = observe(args.namespace)
    if args.draft_dir:
        print(
            "Evidence rows added",
            install(args.draft_dir, args.namespace, report, records),
        )
    failed = 0
    for unit, trial in zip(program["units"], records, strict=True):
        stats = trial_counts(unit["logic"], trial)
        print(trial["entry"], "matched", stats["matched"], "of", stats["total"])
        failed += stats["different"]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
