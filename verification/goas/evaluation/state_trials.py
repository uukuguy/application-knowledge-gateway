"""Verify six fixed synthetic entries and count only distinct inputs to each dependency cone."""

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer.metrics import verify
from verification.synthetic_trials import install, receipt
from workbench.claims import trial_counts
from workbench.recovery import walk

from .sets import jars, scan
from .state_eval import ENTRIES, CASES, reference, reproduce
from .state_inputs import contracts, codes


def input_keys(program, material):
    """Follow only value dependencies and the structured reader paths in normalized IR."""
    sources = {s["reader"]: s["key"] for s in material["rows"]["sources"]}
    units = {u["logic"]["entry"]: u["logic"]["clauses"] for u in program["units"]}

    def collect(entry, stack):
        if entry in stack:
            raise ValueError("cyclic dependency")
        found = set()
        for clause in units[entry]:
            value = clause["value"]
            if clause["kind"] == "dependency":
                if value["kind"] != "value":
                    raise ValueError("uncertain dependency")
                found.update(collect(value["entry"], stack | {entry}))
            elif clause["kind"] == "return":
                for _, node in walk(value):
                    if node.get("callee") in sources:
                        found.add(sources[node["callee"]])
            elif clause["kind"] == "operand":
                found.add(sources[value["route"][0]])
        if not found:
            raise ValueError("unresolved input scope")
        return found

    return {entry: sorted(collect(entry, set())) for entry in ENTRIES}


def distinct(keys, j, expected, actual):
    result = {}
    for payload, left, right in zip(CASES, expected, actual, strict=True):
        inputs = tuple((key, payload[key]) for key in keys)
        pair = left[j], right[j]
        if result.setdefault(inputs, pair) != pair:
            raise ValueError("unaccounted input changed the outcome")
    return [(args, l, r) for args, (l, r) in result.items()]


def compare_cases(report, program, namespace, expected):
    catalog, inputs = contracts()
    checked = verify(report, catalog, inputs)
    if not any(
        g["kind"] == "set_sorted" and "gap" not in g for g in checked["pipelines"]
    ):
        raise ValueError("unverified state conditions")
    actual = reproduce(program, inputs)
    keys = input_keys(program, inputs)
    suite = digest(
        dict(
            cases=CASES,
            check=digest(checked),
            keys=keys,
            reference=sha256(
                (Path(__file__).parent / "samples/StateProbe.java").read_bytes()
            ).hexdigest(),
        )
    )
    defs = {u["logic"]["entry"]: u["logic"] for u in program["units"]}
    return [
        receipt(
            defs[entry],
            namespace,
            "state-chain-ir-v1",
            suite,
            distinct(keys[entry], i, expected, actual),
        )
        for i, entry in enumerate(ENTRIES)
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draft-dir", type=Path)
    parser.add_argument("--namespace", default="goas-llm-states")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        paths = jars(folder)
        report, program = scan(folder, paths, codes=codes())
        records = compare_cases(
            report, program, args.namespace, reference(folder, paths)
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
            counts["suite"][:12],
        )
    if args.draft_dir:
        print(
            "Evidence rows added",
            install(args.draft_dir, args.namespace, report, records),
        )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
