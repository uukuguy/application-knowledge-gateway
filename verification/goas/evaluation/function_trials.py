"""Only rebuild fixed synthetic fixtures. Record separate per-entry comparisons."""

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer.metrics import verify
from verification.synthetic_trials import install, receipt
from workbench.claims import trial_counts
from .function_inputs import contracts
from .functions import CASES, ENTRIES, reference, reproduce
from .sets import jars, scan


def compare_cases(report, program, namespace, expected):
    catalog, inputs = contracts()
    check = verify(report, catalog, inputs)
    if {r["method"] for r in check["pipelines"]} != set(ENTRIES):
        raise ValueError("incomplete synthetic pipeline contract")
    actual = reproduce(program, inputs)
    suite = digest(
        dict(
            inputs=CASES,
            check=digest(check),
            reference=sha256(
                (Path(__file__).parent / "samples/FunctionProbe.java").read_bytes()
            ).hexdigest(),
        )
    )
    definitions = {u["logic"]["entry"]: u["logic"] for u in program["units"]}
    return [
        receipt(
            definitions[entry],
            namespace,
            "functions-ir-v1",
            suite,
            [
                (args, left[j], right[j])
                for args, left, right in zip(CASES, expected, actual, strict=True)
            ],
        )
        for j, entry in enumerate(ENTRIES)
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draft-dir", type=Path)
    parser.add_argument("--namespace", default="goas-llm-functions")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        paths = jars(folder)
        report, program = scan(folder, paths, functions=True)
        records = compare_cases(
            report, program, args.namespace, reference(folder, paths)
        )
    if args.draft_dir:
        print(
            "Evidence rows added",
            install(args.draft_dir, args.namespace, report, records),
        )
    failures = 0
    definitions = {u["logic"]["entry"]: u["logic"] for u in program["units"]}
    for trial in records:
        counts = trial_counts(definitions[trial["entry"]], trial)
        failures += counts["different"]
        print(
            trial["entry"],
            "matched",
            counts["matched"],
            "of",
            counts["total"],
            "suite",
            counts["suite"],
        )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
