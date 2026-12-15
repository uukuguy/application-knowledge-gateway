"""Validate portable evidence and recompute candidates locally, without a JDK."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

from .discover import identify, owner, TYPE
from . import facts, returns, queries, iterables, pipelines, states, ordered_rows
from .field import FIELDS, SCHEMA, encode

METHOD = re.compile(
    r"[\w$/]+\.(?:[\w$]+|<init>|<clinit>):\((?:" + TYPE + r")*\)(?:V|" + TYPE + r")"
)
HEX = re.compile("[0-9a-f]{64}")


def require(condition, message="invalid field metadata"):
    if not condition:
        raise ValueError(message)


def unpack(raw, expected=None):
    require(len(raw) <= 64 << 20, "field package too large")
    if expected is not None:
        require(sha256(raw).hexdigest() == expected, "transfer checksum mismatch")
    env = json.loads(raw)
    require(
        set(env) == {"payload", "sha256"} and encode(env) == raw,
        "expected canonical field package",
    )
    p = env["payload"]
    require(sha256(encode(p)).hexdigest() == env["sha256"], "payload checksum mismatch")
    loops = p["schema"] == "akg.field/8"
    decisions = loops or p["schema"] == "akg.field/7"
    functions = decisions or p["schema"] == "akg.field/6"
    collections = functions or p["schema"] == "akg.field/5"
    query = p["schema"] == "akg.field/4" or (collections and "queries" in p)
    logic = collections or query or p["schema"] == "akg.field/3"
    enhanced = logic or p["schema"] == "akg.field/2"
    require(
        set(p)
        == set(FIELDS)
        | {"schema", "executable"}
        | ({"facts"} if enhanced else set())
        | ({"returns"} if logic else set())
        | ({"queries"} if query else set())
        | ({"collections"} if collections else set())
        | ({"functions"} if functions else set())
        | ({"states"} if decisions else set())
        | ({"ordered_rows"} if loops else set())
        and (enhanced or p["schema"] == SCHEMA)
        and p["executable"] is False
    )
    artifacts, classes, methods, sites, gaps = snapshot = tuple(p[k] for k in FIELDS)
    require(isinstance(artifacts, list) and 0 < len(artifacts) <= 1024)
    require(
        isinstance(classes, dict)
        and len(classes) <= 10000
        and isinstance(methods, dict)
    )
    require(isinstance(sites, list) and isinstance(gaps, list))
    for i, a in enumerate(artifacts):
        require(
            set(a) == {"id", "name", "sha256"} and type(a["id"]) is int and a["id"] == i
        )
        require(
            HEX.fullmatch(a["sha256"])
            and re.fullmatch(r"[^/\\\x00-\x1f]{1,512}", a["name"])
        )
    for key, c in classes.items():
        require(re.fullmatch(r"[\w$/]+", key) and set(c) == {"artifact", "sha256"})
        require(
            type(c["artifact"]) is int
            and 0 <= c["artifact"] < len(artifacts)
            and HEX.fullmatch(c["sha256"])
        )
    for key, flags in methods.items():
        require(
            METHOD.fullmatch(key) and owner(key) in classes and isinstance(flags, list)
        )
        require(
            set(flags)
            <= {"public", "abstract", "native", "static", "private", "protected"}
        )
    seen = set()
    for site in sites:
        require(
            set(site) == {"caller", "callee", "offset"} and site["caller"] in methods
        )
        require(
            METHOD.fullmatch(site["callee"])
            and type(site["offset"]) is int
            and 0 <= site["offset"] <= 65535
        )
        key = site["caller"], site["offset"]
        require(key not in seen, "duplicate site")
        seen.add(key)
    for gap in gaps:
        kind = gap["kind"]
        if kind == "dynamic_site":
            require(
                set(gap) == {"kind", "caller", "offset"} and gap["caller"] in methods
            )
            require(type(gap["offset"]) is int and 0 <= gap["offset"] <= 65535)
        elif kind == "duplicate_class":
            require(
                set(gap) == {"kind", "owner", "artifacts"}
                and gap["owner"] not in classes
            )
            require(
                len(gap["artifacts"]) >= 2
                and all(
                    type(i) is int and 0 <= i < len(artifacts) for i in gap["artifacts"]
                )
            )
        else:
            require(
                kind == "skipped_entry" and set(gap) == {"kind", "entry", "artifact"}
            )
            require(
                type(gap["artifact"]) is int
                and 0 <= gap["artifact"] < len(artifacts)
                and isinstance(gap["entry"], str)
            )
    if enhanced:
        facts.validate(p["facts"], methods, sites)
        if logic:
            returns.validate(p["returns"], methods, sites, p["facts"])
            if query:
                queries.validate(p["queries"], sites, p["returns"])
            if collections:
                iterables.validate(
                    p["collections"], methods, sites, p["facts"], p["returns"]
                )
                if functions:
                    pipelines.validate(
                        p["functions"], methods, sites, gaps, p["facts"], p["returns"]
                    )
                if decisions:
                    states.validate(
                        p["states"], methods, sites, p["facts"], p["returns"]
                    )
                if loops:
                    ordered_rows.validate(
                        p["ordered_rows"], methods, sites, p["facts"], p["returns"]
                    )
                return (
                    *snapshot,
                    p["facts"],
                    p["returns"],
                    p.get("queries"),
                    p["collections"],
                    *([p["functions"]] if functions else []),
                    *([p["states"]] if decisions else []),
                    *([p["ordered_rows"]] if loops else []),
                )
            if query:
                return (*snapshot, p["facts"], p["returns"], p["queries"])
            return (*snapshot, p["facts"], p["returns"])
        return (*snapshot, p["facts"])
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--anchors", type=Path)
    mode.add_argument(
        "--list-owner", help="list observed signatures for an exact JVM class"
    )
    parser.add_argument("--external", action="append", default=[])
    parser.add_argument("--sha256")
    parser.add_argument(
        "--draft-dir", type=Path, help="explicit AKG workbench state directory"
    )
    parser.add_argument(
        "--namespace", help="stable application identity for draft import"
    )
    parser.add_argument(
        "--suggestions", type=Path, help="optional evidence-bound review notes"
    )
    parser.add_argument("--audit", type=Path, help="AKG model inference audit")
    parser.add_argument(
        "--entries",
        type=Path,
        help="one exact JVM entry per line, includes called units",
    )
    parser.add_argument(
        "--catalog", type=Path, help="local object catalog for review hints"
    )
    args = parser.parse_args()
    try:
        with args.package.open("rb") as f:
            raw = f.read((64 << 20) + 1)
        snapshot = unpack(raw, args.sha256)
        if args.list_owner:
            require(
                not (
                    args.namespace
                    or args.draft_dir
                    or args.suggestions
                    or args.audit
                    or args.catalog
                    or args.entries
                ),
                "listing is read only",
            )
            signatures = sorted(
                {
                    s["callee"]
                    for s in snapshot[3]
                    if owner(s["callee"]) == args.list_owner and ".<" not in s["callee"]
                }
            )
            require(signatures, "no matching method references")
            print("\n".join(signatures))
            return 0
        report = identify(
            snapshot, args.anchors.read_text().splitlines(), args.external
        )
        report["package_sha256"] = sha256(raw).hexdigest()
        if args.draft_dir:
            require(
                args.namespace and args.sha256,
                "import requires --namespace and --sha256",
            )
            from .store import save

            notes = (
                json.loads(args.suggestions.read_text()) if args.suggestions else None
            )
            report["import"] = save(
                report,
                args.draft_dir,
                args.namespace,
                notes,
                audit=json.loads(args.audit.read_text()) if args.audit else None,
                catalog=json.loads(args.catalog.read_text()) if args.catalog else None,
                transfer=(raw, args.sha256),
                entries=args.entries.read_text().splitlines() if args.entries else None,
            )
        elif (
            args.namespace
            or args.suggestions
            or args.audit
            or args.catalog
            or args.entries
        ):
            parser.error("use --draft-dir to import")
    except (
        KeyError,
        TypeError,
        ValueError,
        OSError,
        AttributeError,
        RecursionError,
        sqlite3.Error,
    ) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
    return (
        0
        if report["units"]
        and not any(g["kind"] != "dynamic_site" for g in report["gaps"])
        else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())
