"""Reconcile supplied stacks with injected readers and their exact SDK calls."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

from .discover import owner
from .dispatch import conditional_paths
from .evidence_file import read
from .receive import HEX
from .review import revision
from .sdk_scope import inspect, load, scan_arguments


def missing(reason):
    # No partial list of verified hops for a broken chain.
    return dict(status="inconclusive", gap=reason, sites=[], bindings=[])


def match(event, entry, classes, index, choices):
    frames, anchor = event["frames"], event["anchor"]
    if not frames and anchor is None:
        return missing("no_stack_observed")
    if anchor not in entry["conditional_anchors"]:
        return missing("anchor")
    if not frames or frames[0]["method"] != entry["entry"]:
        return missing("entry")
    sites, bindings = [], []
    for i, frame in enumerate(frames):
        if (
            set(frame) != {"method", "offset", "class_sha256"}
            or type(frame["offset"]) is not int
        ):
            return missing("frame")
        method = frame["method"]
        site = index.get((method, frame["offset"]))
        if not site:
            return missing("call_site")
        if frame["class_sha256"] != classes[owner(method)]["sha256"]:
            return missing("class_revision")
        sites.append(site["site"])
        callee = site["callee"]
        if i + 1 == len(frames):
            if callee != anchor:
                return missing("sdk_call")
            break
        next_method = frames[i + 1]["method"]
        if callee in choices:
            if anchor not in choices[callee].get(next_method, ()):
                return missing("implementation")
            bindings.append(i)
        elif callee != next_method:
            return missing("nonadjacent_frames")
    if not bindings:
        return missing("no_injected_reader")
    return dict(
        status="stack_match",
        gap=None,
        sites=sites,
        bindings=[
            dict(
                frame=i,
                site=sites[i],
                target_site=sites[i + 1],
                class_sha256=frames[i + 1]["class_sha256"],
            )
            for i in bindings
        ],
    )


def reconcile(application, sdk, sha, sdk_sha, origin, trace, trace_sha):
    """One event refers to one observation, never the absence of another branch."""
    if (
        set(trace)
        != {"schema", "artifacts", "sdk_artifacts", "sdk_origin", "entry", "events"}
        or trace["schema"] != "akg.dispatch-trace/1"
        or not isinstance(trace["events"], list)
        or not 1 <= len(trace["events"]) <= 256
    ):
        raise ValueError("invalid trace")
    groups = defaultdict(dict)
    for event in trace["events"]:
        if (
            set(event) != {"event_sha256", "anchor", "frames"}
            or not HEX.fullmatch(event["event_sha256"])
            or not isinstance(event["frames"], list)
            or len(event["frames"]) > 128
        ):
            raise ValueError("invalid observation")
        groups[event["event_sha256"]][revision(event)] = event

    hints = conditional_paths(application, sdk, inspect(application, sdk))
    entry = next((e for e in hints["entries"] if e["entry"] == trace["entry"]), None)
    index = {(s["caller"], s["offset"]): s for s in hints["calls"]}
    choices = {
        d["declaration"]: {
            a["method"]: a["possible_anchors"] for a in d["alternatives"]
        }
        for d in hints["interfaces"]
    }
    gaps = [
        field
        for field, scan in (("artifacts", application), ("sdk_artifacts", sdk))
        if trace[field] != [a["sha256"] for a in scan[0]]
    ]
    if trace["sdk_origin"] != origin:
        gaps.append("sdk_origin")
    if not entry:
        gaps.append("no_conditional_entry")

    events = {}
    for ref, observations in sorted(groups.items()):
        if len(observations) != 1:
            events[ref] = missing("conflicting_observations")
        elif gaps:
            events[ref] = missing("trace_scope")
        else:
            (event,) = observations.values()
            events[ref] = match(event, entry, application[1], index, choices)
    matches = sum(e["status"] == "stack_match" for e in events.values())
    return dict(
        schema="akg.dispatch-check/1",
        application=sha,
        sdk=sdk_sha,
        sdk_origin=origin,
        trace=trace_sha,
        application_scan_gaps=len(application[4]),
        sdk_scan_gaps=len(sdk[4]),
        coverage="supplied_stacks",
        gaps=gaps,
        duplicates=len(trace["events"]) - sum(map(len, groups.values())),
        events=events,
        matched=matches,
        status="stack_match" if matches == len(events) else "inconclusive",
        authenticity_verified=False,
        read_semantics_verified=False,
        production_verified=False,
        executable=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    scan_arguments(parser)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--trace-sha", required=True)
    args = parser.parse_args()
    try:
        trace = read(args.trace, args.trace_sha, limit=1 << 20)
        result = reconcile(
            load(args.package, args.sha),
            load(args.sdk_package, args.sdk_sha),
            args.sha,
            args.sdk_sha,
            args.sdk_origin,
            trace,
            args.trace_sha,
        )
    except (ValueError, OSError, KeyError, AttributeError, TypeError, RecursionError):
        print("Invalid scans, dispatch trace or transfer checksum.", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result["status"] == "stack_match" else 2


if __name__ == "__main__":
    raise SystemExit(main())
