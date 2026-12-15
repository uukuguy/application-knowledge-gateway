"""Check the selected function directly against a bounded local SQLite projection."""

import argparse
import asyncio
from hashlib import sha256
import json
import logging
from pathlib import Path
import sys

from akg.knowledge import digest
from workbench.selector_boundary import HEX, backend_summary
from .akg_line_selector import select_line_ids_by_voltage
from .backend import direct, profile_path
from .guard import check, Stopped
from .local import OBJECTS


def verify(sample):
    """Compare the ordered result with a reverse lookup in the same dictionary."""
    source = sample.evidence
    check(
        source["kind"] == "sqlite_snapshot"
        and source["access"] == "in_process"
        and source["environment"] == "historical_copy"
        and source["object"] == OBJECTS["circuits"]
        and 1 <= len(sample.rows) == source["accepted"] <= 32
        and len(source["receipts"]) == 2
        and sample.kv_by_code,
        "expected direct local line projection",
    )
    lines = sample.lines
    # Invert the dictionary separately. This retains all aliases and neither
    # parses the Java wire format nor uses the selector to predict its own output.
    groups = {}
    for code, kv in sample.kv_by_code.items():
        if kv is not None:
            groups.setdefault(kv, set()).add(code)
    used = {code for _, code in sample.rows}
    observed = sorted(kv for kv, codes in groups.items() if used & codes)
    check(observed and tuple(observed) == sample.voltages, "voltage coverage differs")
    absent = next(k for k in range(1, 34) if k not in observed)
    counts = []
    for kv in [*observed, absent]:
        codes = groups.get(kv, set())
        expected = [uid for uid, code in sample.rows if code in codes]
        actual = select_line_ids_by_voltage(lines, kv)
        check(actual == expected, "ordered selection differs from the code lookup")
        counts.append(len(actual))
    check(sum(counts) == len(lines), "incomplete line coverage")
    module = Path(__file__).with_name("akg_line_selector.py")
    return backend_summary(source, sha256(module.read_bytes()).hexdigest(), counts)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, choices=range(1, 33), default=12)
    parser.add_argument("--expected-check", help="SHA-256 of the recorded direct check")
    args = parser.parse_args(argv)
    logging.disable(logging.CRITICAL)
    try:
        if args.expected_check is not None:
            check(HEX.fullmatch(args.expected_check), "invalid direct check digest")
        sample = asyncio.run(direct("circuits", args.limit, profile_path()))
        result = verify(sample)
        if args.expected_check is not None:
            check(
                digest(result) == args.expected_check,
                "direct check differs: verify backend wheels, snapshot, limit and module",
            )
    except Exception as error:
        # Provider exceptions can include raw rows or local configuration.
        reason = str(error) if isinstance(error, Stopped) else type(error).__name__
        print("Local selector check stopped", reason, file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
