"""Local control for anonymous column alignment. No JVM, MCP transport or field evidence writes."""

import argparse
import asyncio
import json
import logging
from pathlib import Path
import sys

from akg.knowledge import digest
from analyzer.field_alignment import Reference, Window, align
from analyzer.reader_usage import replay
from analyzer.snapshot_catalog import PROVIDER
from .backend import direct, profile_path
from .embedded import verify
from .guard import check, Stopped


def selector(profile):
    # The caller is a structural hypothesis. Neither an entry name nor a catalog label selects it.
    choices = [item for item in profile["selector_shapes"] if item["predicate"] == "eq"]
    check(len(choices) == 1, "need one unambiguous equality selector")
    return choices[0]


def compare(profile, sample):
    shape = selector(profile)
    source = sample.evidence
    checked = verify(sample)
    obj = sample.catalog_object
    check(
        obj and obj["id"] == source["object"] and len(sample.catalog_fields) == 2,
        "need the catalog of the measured projection",
    )
    snapshot = dict(
        schema="akg.catalog-projection/1",
        provider=PROVIDER,
        origin="sqlite_snapshot",
        source=source["identity"],
        snapshot=source["snapshot"],
        contract=source["contract"],
        objects=[obj],
    )
    uid, code = sample.catalog_fields
    fields = ((code, "raw"), (uid, "raw"), (code, "dictionary_integer"))

    def window(rows, raw=False):
        # This constructs a controlled, anonymous two-column input from the very
        # same historical rows. It cannot establish how a live bus encodes them.
        observed = tuple(
            (key, str(value if raw else sample.kv_by_code[value]))
            for key, value in reversed(rows)
        )
        reference = Reference(
            obj["ref"],
            fields,
            tuple(
                (str(value), key, str(sample.kv_by_code[value])) for key, value in rows
            ),
        )
        return Window(
            profile["report"], shape["reader"], digest(snapshot), observed, (reference,)
        )

    rows = sample.rows
    check(len(rows) >= 2, "need two disjoint windows")
    middle = len(rows) // 2
    first, last = rows[::2], rows[1::2]
    cases = {
        "contiguous": (window(rows[:middle]), window(rows[middle:])),
        "alternating": (window(first), window(last)),
        "raw_codes": (window(first, True), window(last, True)),
        "changed_encoding": (window(first), window(last, True)),
    }
    comparisons = {k: align(profile, snapshot, *pair) for k, pair in cases.items()}
    return dict(
        schema="akg.local-position-control/1",
        report=profile["report"],
        source_check=digest(checked),
        snapshot=source["snapshot"],
        source_truncated=source["receipts"][0]["truncated"],
        accepted=len(rows),
        comparisons=comparisons,
        actual_bus_observed=False,
        independent_reference_verified=False,
        executable=False,
        published=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--limit", type=int, choices=range(2, 33), default=12)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        profile = replay(args.report, args.package, args.sha)
        selector(profile)
        sample = asyncio.run(
            direct("circuits", args.limit, profile_path(), with_catalog=True)
        )
        result = compare(profile, sample)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
    except Exception as error:
        reason = str(error) if isinstance(error, Stopped) else type(error).__name__
        print("Local field control stopped", reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
