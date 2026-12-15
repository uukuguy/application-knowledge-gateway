"""Check S07 handoff consistency locally. No transport, publication or holdout rows."""

import argparse
from datetime import date, datetime
import json
from pathlib import Path
import sys

from akg.compare import SCOPE, compare, known_reference
from akg.knowledge import digest
from .discover import identify
from .evidence_file import read
from .sdk_scope import inspect, load, scan_arguments


def day(value):
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return parsed
    except (TypeError, ValueError):
        pass
    return None


def timestamp(value):
    try:
        return "T" in value and datetime.fromisoformat(value).utcoffset() is not None
    except (TypeError, ValueError):
        return False


def sites(report, entry):
    """Return only the direct calls in this entry's static slice, with multiplicity."""
    unit = next((u for u in report["units"] if u["entry"] == entry), None)
    if unit is None:
        return []
    return [
        {k: call[k] for k in ("caller", "callee", "offset")}
        for i in unit["site_ids"]
        if (call := report["calls"][i])["callee"] in unit["anchors"]
    ]


def check_trace(application, sdk, report, manifest, sha, gaps):
    replay = identify(application, report["anchors"], report["external"])
    replay["package_sha256"] = sha
    rev = digest(replay)
    if digest(report) != rev or manifest.get("report") != rev:
        gaps.add("report_replay")
    if replay["gaps"]:
        gaps.add("application_coverage")
    if sdk[4]:
        gaps.add("sdk_coverage")
    entry = manifest.get("entry")
    observed = sites(replay, entry)
    if not observed:
        gaps.add("entry_not_reached")
    declared = manifest.get("sites")
    if not isinstance(declared, list) or sorted(map(digest, declared)) != sorted(
        map(digest, observed)
    ):
        gaps.add("call_sites")
    rows = inspect(application, sdk)
    reasons = {row["signature"]: row["reason"] for row in rows}
    for call in observed:
        if reasons.get(call["callee"]) not in {"review_required", "concrete_method"}:
            gaps.add("sdk_declaration")

    # A report can replay exactly even when its original anchor list omitted a source.
    anchors = set(replay["anchors"])
    extra = {
        sig for sig, reason in reasons.items() if reason == "review_required"
    } - anchors
    if extra:
        wider = identify(application, anchors | extra, replay["external"])
        if any(c["callee"] in extra for c in sites(wider, entry)):
            gaps.add("unreviewed_sources")
    return dict(
        report=rev,
        direct_sites=len(observed),
        anchors=len({s["callee"] for s in observed}),
        application_gaps=len(replay["gaps"]),
        sdk_gaps=len(sdk[4]),
    )


def check_scope(manifest, samples, gaps):
    scope = manifest.get("scope", {})
    for key in SCOPE:
        if not known_reference(scope.get(key)) or any(
            s["scope"][key] != scope[key] for s in samples
        ):
            gaps.add("scope_" + key)
    start, when, end = (
        day(manifest.get("effective_from")),
        day(scope.get("business_date")),
        day(manifest.get("effective_until")),
    )
    if not (start and when and end and start <= when < end):
        gaps.add("deployment_window")
    for side, snapshot in zip(("reference", "candidate"), samples, strict=True):
        desc = manifest.get(side, {})
        if desc.get("sha256") != digest(snapshot):
            gaps.add(side + "_snapshot")
        if not timestamp(desc.get("generated_at")):
            gaps.add(side + "_generated_at")
        for field in ("role", "region", "row_scope", "view_revision"):
            if (
                not known_reference(manifest.get(field))
                or desc.get(field) != manifest[field]
            ):
                gaps.add(side + "_" + field)
    holdout = manifest.get("holdout", {})
    reserve = day(holdout.get("business_date"))
    region = holdout.get("region")
    ref = holdout.get("reservation_ref")
    if (
        set(holdout) != {"business_date", "region", "reservation_ref"}
        or not reserve
        or not known_reference(region)
        or not known_reference(ref)
        or ref.strip() in [s["evidence_ref"].strip() for s in samples]
        or not known_reference(manifest.get("region"))
        or (reserve == when and region.strip() == manifest["region"].strip())
    ):
        gaps.add("holdout")


def assess(
    application, sdk, sha, sdk_sha, origin, report, manifest, reference, candidate
):
    """Compare the declared registration with checked transfers and both inventories."""
    if manifest.get("schema") != "akg.s07.intake/1":
        raise ValueError("invalid intake format")
    pair = compare(reference, candidate)
    gaps = set()
    for field in (
        "deployment_ref",
        "implementation_ref",
        "config_ref",
        "view_ref",
        "arguments_ref",
        "branches_ref",
        "access_ref",
        "definition_ref",
    ):
        if not known_reference(manifest.get(field)):
            gaps.add(field)
    for key, scan in (("artifacts", application), ("sdk_artifacts", sdk)):
        if manifest.get(key) != [a["sha256"] for a in scan[0]]:
            gaps.add(key)
    if origin != manifest.get("sdk_origin"):
        gaps.add("sdk_origin")
    check_scope(manifest, (reference, candidate), gaps)
    trace = check_trace(application, sdk, report, manifest, sha, gaps)
    return dict(
        schema="akg.s07.intake-check/1",
        sdk_origin=origin,
        application=sha,
        sdk=sdk_sha,
        registration=digest(manifest),
        trace=trace,
        snapshots=[s["sha256"] for s in pair["inputs"]],
        comparison=dict(
            status=pair["status"],
            blockers=pair["blockers"],
            differences=len(pair["differences"]),
            unresolved=len(pair["unresolved"]),
        ),
        gaps=sorted(gaps),
        status="inconclusive" if gaps else pair["status"],
        authenticity_verified=False,
        permission_equivalence_verified=False,
        holdout_tested=False,
        production_verified=False,
        executable=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    scan_arguments(parser)
    for name in ("report", "manifest", "reference", "candidate"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--manifest-sha", required=True)
    args = parser.parse_args()
    try:
        manifest = read(args.manifest, args.manifest_sha)
        result = assess(
            load(args.package, args.sha),
            load(args.sdk_package, args.sdk_sha),
            args.sha,
            args.sdk_sha,
            args.sdk_origin,
            read(args.report),
            manifest,
            read(args.reference),
            read(args.candidate),
        )
    except (
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        OSError,
        RecursionError,
    ):
        print(
            "Invalid S07 inputs or checksum. Check local files and schemas.",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return {"sample_match": 0, "different": 1, "inconclusive": 2}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
