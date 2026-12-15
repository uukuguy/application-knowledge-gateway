"""Propose static service boundaries and check selection loss from two field scans."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

from .discover import SIGNATURE, closure, identify, owner
from .dispatch import conditional_paths
from .receive import unpack
from .review import revision

ORIGINS = ("epri_local", "site_candidate", "synthetic")


def load(path, checksum):
    with path.open("rb") as stream:
        return unpack(stream.read((64 << 20) + 1), checksum)


def duplicates(snapshot):
    return {g["owner"] for g in snapshot[4] if g["kind"] == "duplicate_class"}


def inspect(application, sdk):
    """Follow explicit internal edges only. Never infer read semantics from a name."""
    artifacts, classes, methods, sites, _ = application[:5]
    sdk_artifacts, declarations, signatures = sdk[:3]
    ambiguous = duplicates(sdk)
    conflicts = duplicates(application)
    contracts = declarations.keys() | ambiguous
    edges = defaultdict(set)
    calls = defaultdict(list)
    for site in sites:
        src, dst = site["caller"], site["callee"]
        if owner(src) in contracts:
            continue
        if owner(dst) in contracts:
            calls[dst].append(site)
        elif dst in methods:
            edges[src].add(dst)
        elif owner(dst) not in classes and not owner(dst).startswith(
            ("java/", "javax/")
        ):
            # A new SDK can move an entire owner out of the supplied class set.
            # An external prefix must not make those observations disappear.
            calls[dst].append(site)
    roots = {
        m
        for m in methods
        if classes[owner(m)]["artifact"] == 0 and owner(m) not in contracts
    }
    reachable = closure(roots, edges)
    rows = []
    for target, references in sorted(calls.items()):
        name = owner(target)
        declaration = declarations.get(name)
        flags = signatures.get(target, [])
        locations = [
            dict(
                caller=site["caller"],
                offset=site["offset"],
                artifact=artifacts[classes[owner(site["caller"])]["artifact"]][
                    "sha256"
                ],
                reachable=site["caller"] in reachable,
            )
            for site in sorted(references, key=lambda s: (s["caller"], s["offset"]))
        ]
        if name in ambiguous:
            reason = "duplicate_sdk_class"
        elif declaration is None:
            reason = "outside_sdk"
        elif name in conflicts or (
            name in classes and classes[name]["sha256"] != declaration["sha256"]
        ):
            reason = "application_sdk_conflict"
        elif target not in signatures:
            reason = "missing_sdk_signature"
        elif not SIGNATURE.fullmatch(target):
            reason = "initializer"
        elif target.endswith(")V"):
            reason = "void_result"
        elif "public" not in flags or {"private", "protected", "static"} & set(flags):
            reason = "not_public_instance"
        elif "abstract" not in flags:
            reason = "concrete_method"
        elif not any(site["reachable"] for site in locations):
            reason = "unreached"
        else:
            reason = "review_required"
        rows.append(
            dict(
                signature=target,
                reason=reason,
                sites=locations,
                sdk_flags=flags,
                sdk_artifact=sdk_artifacts[declaration["artifact"]]["sha256"]
                if declaration
                else None,
            )
        )
    return rows


def summary(report):
    return dict(
        report=revision(report),
        anchors=report["anchors"],
        entries=len(report["units"]),
        calls=len(report["calls"]),
        gaps=report["gaps"],
    )


def selection_diff(proposed, selected):
    """A successful replay covers only the methods it was given."""
    before, after = set(proposed["anchors"]), set(selected["anchors"])
    left = {u["entry"]: set(u["anchors"]) for u in proposed["units"]}
    right = {u["entry"]: set(u["anchors"]) for u in selected["units"]}
    return dict(
        omitted=sorted(before - after),
        additional=sorted(after - before),
        lost_entries=sorted(left.keys() - right.keys()),
        additional_entries=sorted(right.keys() - left.keys()),
        partial=[
            dict(entry=entry, missing=sorted(left[entry] - right[entry]))
            for entry in sorted(left.keys() & right.keys())
            if left[entry] - right[entry]
        ],
    )


def review(application, sdk, sha, sdk_sha, origin, external=(), selected=None):
    if origin not in ORIGINS:
        raise ValueError("unknown SDK origin")
    rows = inspect(application, sdk)
    proposed = [row["signature"] for row in rows if row["reason"] == "review_required"]

    def replay(anchors):
        return dict(identify(application, anchors, external), package_sha256=sha)

    full = replay(proposed) if proposed else None
    result = dict(
        schema="akg.sdk-scope/1",
        application=sha,
        sdk=sdk_sha,
        sdk_origin=origin,
        rows=rows,
        dispatch=conditional_paths(application, sdk, rows),
        external=sorted(external),
        application_scan_gaps=application[4],
        sdk_scan_gaps=sdk[4],
        proposal=summary(full) if full else None,
        selection=None,
        difference=None,
        source_called=False,
        read_semantics_verified=False,
        production_verified=False,
        executable=False,
    )
    if selected is not None:
        choice = replay(selected)
        result["selection"] = summary(choice)
        if full:
            result["difference"] = selection_diff(full, choice)
    return result


def scan_arguments(parser):
    for name in ("package", "sdk-package"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("sha", "sdk-sha"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--sdk-origin", choices=ORIGINS, required=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    scan_arguments(parser)
    parser.add_argument("--external", action="append", default=[])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--anchors", type=Path, help="compare an independent selection")
    mode.add_argument(
        "--signatures", action="store_true", help="just the provisional list"
    )
    args = parser.parse_args()
    try:
        result = review(
            load(args.package, args.sha),
            load(args.sdk_package, args.sdk_sha),
            args.sha,
            args.sdk_sha,
            args.sdk_origin,
            args.external,
            args.anchors.read_text().splitlines() if args.anchors else None,
        )
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        RecursionError,
    ) as exc:
        parser.error(str(exc))
    proposal = result["proposal"]
    if args.signatures:
        if not proposal:
            parser.error("no provisional SDK signatures, inspect the scope report")
        print("\n".join(proposal["anchors"]))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if proposal else 2


if __name__ == "__main__":
    raise SystemExit(main())
