"""Reduce one explicit static call path to a non-executable MCP tool proposal."""

import argparse
import hashlib
import json
from pathlib import Path
import re

from .calls import scan


def propose(report, entry, provider, name):
    if (
        report["schema"] != "akg.calls/1"
        or report["coverage"] != "static_candidates_only"
    ):
        raise ValueError("Expected static call inventory")
    if not all(re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", v) for v in (provider, name)):
        raise ValueError("Invalid provider or tool name")
    # A proposal identifies one path. Never resolve multiple call sites by ordering.
    path, method = [], entry
    while method != report["anchor"]:
        matches = [row for row in report["calls"] if row["caller"] == method]
        if len(matches) != 1 or len(path) >= 3:
            raise ValueError("Missing or ambiguous call path to the anchor")
        site = matches[0]
        path.append(site)
        method = site["callee"]
    if not path:
        raise ValueError("Choose a caller of the anchor")
    lineage = {
        "jar_sha256": report["jar_sha256"],
        "anchor": report["anchor"],
        "calls": path,
        "skipped": len(report["skipped_entries"]),
    }
    encoded = json.dumps(
        lineage, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return {
        "schema": "akg.tool-candidate/1",
        "executable": False,
        "tool": {
            "provider": provider,
            "name": name,
            "revision": hashlib.sha256(encoded.encode()).hexdigest(),
            "lineage": lineage,
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jar", type=Path)
    parser.add_argument("--anchor", required=True)
    parser.add_argument("--entry", required=True)
    parser.add_argument("--provider", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    candidate = propose(
        scan(args.jar, args.anchor), args.entry, args.provider, args.name
    )
    print(json.dumps(candidate, indent=2, ensure_ascii=False))
