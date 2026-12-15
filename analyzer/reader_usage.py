"""Locate anonymous reader columns in replayed return slices, without a row dictionary."""

import argparse
import json
from pathlib import Path
import sys

from workbench.reader_usage import project
from .distill import read
from .evidence_file import read as document
from .logic import replay_source, validate


def usage(report):
    return project(report, validate(report))


def replay(report_path, package_path, sha):
    report = document(report_path)
    replay_source(report, read(package_path), sha)
    return usage(report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--sha", required=True)
    args = parser.parse_args()
    try:
        result = replay(args.report, args.package, args.sha)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        RecursionError,
    ):
        print(
            "Reader inspection stopped. Check the scan, SHA-256 and report.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
