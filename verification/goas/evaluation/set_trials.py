"""Independent Java versus recovered Logic IR on the fixed, synthetic GOAS inputs."""

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer.metrics import verify
from verification.synthetic_trials import install, receipt
from workbench.claims import trial_counts
from .returns import FIXTURE
from .sets import BOUNDARIES, ENTRY, POINTS, contracts, jars, reference, reproduce, scan


def compare_cases(folder, paths, report, program, namespace):
    raw, material = contracts()
    check = verify(report, raw, material)
    (group,) = check["collections"]
    if group["method"] != ENTRY:
        raise ValueError("unbound synthetic collection")
    (ir,) = [u["logic"] for u in program["units"] if u["logic"]["entry"] == ENTRY]
    cases = []
    for rows, points in [
        (FIXTURE, POINTS),
        *((r, [(5, "A", "B")]) for r in BOUNDARIES),
    ]:
        outputs = reference(folder, paths, rows, points)
        actual = reproduce(program, material, rows, points)
        cases.extend(
            ((rows, point), left, right)
            for point, left, right in zip(points, outputs, actual, strict=True)
        )
    probe = Path(__file__).parent / "samples/SetProbe.java"
    suite = digest(
        dict(
            inputs=[c[0] for c in cases],
            reference=sha256(probe.read_bytes()).hexdigest(),
            check=digest(check),
        )
    )
    return ir, receipt(ir, namespace, "collection-ir-v1", suite, cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draft-dir", type=Path)
    parser.add_argument("--namespace", default="goas-llm-sets")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        paths = jars(folder)
        report, program = scan(folder, paths)
        ir, trial = compare_cases(folder, paths, report, program, args.namespace)
    if args.draft_dir:
        print(
            "Evidence rows added",
            install(args.draft_dir, args.namespace, report, [trial]),
        )
    stats = trial_counts(ir, trial)
    print(
        ENTRY,
        "matched",
        stats["matched"],
        "of",
        stats["total"],
        "suite",
        stats["suite"],
    )
    return 1 if stats["different"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
