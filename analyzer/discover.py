"""Reverse explicit JVM calls from bus signatures to reviewable unit candidates."""

import argparse
from collections import defaultdict, deque
import json
from pathlib import Path
import re
import subprocess
from zipfile import BadZipFile

from .inventory import inventory
from . import query_flow, iterables, pipelines, states, ordered_rows
from .columns import operand_lineage
from .value_flow import link, argument_paths

TYPE = r"\[*(?:[BCDFIJSZ]|L[\w$/]+;)"
SIGNATURE = re.compile(r"[\w$/]+\.[\w$]+:\((?:" + TYPE + r")*\)(?:V|" + TYPE + r")")


def owner(method):
    return method.split(".", 1)[0]


def closure(seeds, graph):
    seen = set(seeds)
    queue = deque(sorted(seen))
    while queue:
        for target in sorted(graph[queue.popleft()] - seen):
            seen.add(target)
            queue.append(target)
    return seen


def implementations(facts):
    """Potential targets only. Keep overloads separate, including the return descriptor."""
    alternatives = defaultdict(set)
    for method, rows in (facts or {}).items():
        for _, kind, value in rows:
            if kind == "implements":
                alternatives[value + "." + method.split(".", 1)[1]].add(method)
    return alternatives


def discover(app, dependencies, anchors, external=()):
    return identify(inventory([app, *dependencies]), anchors, external)


def identify(snapshot, anchors, external=()):
    anchors = sorted(set(anchors))
    if not anchors or not all(SIGNATURE.fullmatch(a) for a in anchors):
        raise ValueError("Supply full JVM method signatures")
    if any(not re.fullmatch(r"[\w$/]+/", prefix) for prefix in external):
        raise ValueError("External package prefixes must end with /")
    artifacts, classes, methods, sites, initial = snapshot[:5]
    facts = snapshot[5] if len(snapshot) >= 6 else None
    slices = snapshot[6] if len(snapshot) >= 7 else None
    if len(snapshot) >= 9:
        slices = iterables.link(snapshot[8], slices, sites, facts)
    functions = None
    if len(snapshot) >= 10:
        slices, functions = pipelines.link(snapshot[9], slices, facts)
    if len(snapshot) >= 11:
        slices = states.link(snapshot[10], slices)
    if len(snapshot) >= 12:
        slices = ordered_rows.link(snapshot[11], slices, facts)
    alternatives = implementations(facts)
    gaps = list(initial)
    if functions:
        consumed = {
            (f["caller"], f["offset"]) for f in functions if f["status"] == "consumed"
        }
        gaps = [
            g
            for g in gaps
            if g["kind"] != "dynamic_site" or (g["caller"], g["offset"]) not in consumed
        ]
    conflicts = {g["owner"] for g in gaps if g["kind"] == "duplicate_class"}
    forward, reverse = defaultdict(set), defaultdict(set)
    roots = {m for m in methods if classes[owner(m)]["artifact"] == 0}
    roots.difference_update(anchors)
    if not roots:
        gaps.append(dict(kind="empty_application"))
    unresolved = []
    for site in sites:
        src, dst = site["caller"], site["callee"]
        target = owner(dst)
        if target in conflicts:
            continue
        if dst in anchors or dst in methods:
            forward[src].add(dst)
            reverse[dst].add(src)
            if dst not in anchors and (
                "abstract" in methods[dst] or "native" in methods[dst]
            ):
                unresolved.append(dict(kind="unresolved_dispatch", **site))
        elif target in classes or not target.startswith(("java/", "javax/", *external)):
            unresolved.append(
                dict(
                    kind="missing_method" if target in classes else "missing_class",
                    **site,
                )
            )
        elif target.startswith("java/lang/reflect/"):
            unresolved.append(dict(kind="reflection", **site))

    # Contract boundaries stop traversal even when the SDK is among the dependencies.
    for anchor in anchors:
        for child in forward.pop(anchor, set()):
            reverse[child].discard(anchor)
    reachable = closure(roots, forward)
    gaps.extend(g for g in unresolved if g["caller"] in reachable)
    distances = {}
    for anchor in anchors:
        if anchor not in reachable:
            gaps.append(dict(kind="anchor_not_reached", anchor=anchor))
            continue
        distance = {anchor: 0}
        queue = deque([anchor])
        while queue:
            dst = queue.popleft()
            for src in sorted(reverse[dst] & reachable):
                if src not in distance:
                    distance[src] = distance[dst] + 1
                    queue.append(src)
        distances[anchor] = distance

    active = {m for dist in distances.values() for m in dist} - set(anchors)
    calls = []
    for site in sites:
        src, dst = site["caller"], site["callee"]
        if src not in active or dst not in forward[src]:
            continue
        depths = {a: dist[dst] for a, dist in distances.items() if dst in dist}
        if depths:
            calls.append(dict(**site, wrapper_depth=depths))
    # A report can fan out to several business operations. Keep value-producing
    # public boundaries, not every shared accessor on the way to the bus.
    boundaries = {}
    for method in sorted(active):
        parents = reverse[method] & active
        if "public" not in methods[method] or method.endswith(")V"):
            continue
        if not parents:
            boundaries[method] = "public_root"
        elif any(p.endswith(")V") and ".<" not in p for p in parents):
            boundaries[method] = "value_to_void_caller"
    units = []
    site_index = defaultdict(list)
    for i, site in enumerate(calls):
        site_index[site["caller"]].append(i)
    for method, reason in boundaries.items():
        scope = closure([method], forward)
        lineage = scope & active
        direct = sorted(src for src in lineage if forward[src].intersection(anchors))
        unit_sites = sorted(i for src in lineage for i in site_index[src])
        units.append(
            dict(
                entry=method,
                reason=reason,
                site_ids=unit_sites,
                readers=direct,
                anchors=[a for a, dist in distances.items() if method in dist],
                dependencies=sorted((lineage & boundaries.keys()) - {method}),
                status="needs_review",
            )
        )
        if slices is not None:
            if functions:
                scope.update(
                    r["target"]
                    for r in functions
                    if r["caller"] in scope
                    and r["status"] == "consumed"
                    and r["role"] in ("map", "filter")
                )
            units[-1]["logic_methods"] = sorted((scope & slices.keys()) - set(anchors))
        if facts is not None:
            units[-1]["evidence_methods"] = sorted(scope.intersection(facts))
            units[-1]["possible_implementations"] = {
                k: sorted(alternatives[k])
                for k in sorted(scope.intersection(alternatives))
            }
    if not units:
        gaps.append(dict(kind="no_value_boundary"))
    # A shared JAR can contain other applications' comparisons. Keep their original
    # facts for review, but never bind them to the current application's readers.
    scope = {m for u in units for m in u.get("evidence_methods", [])}
    bindings = (
        [
            b
            for b in operand_lineage(facts, sites, calls, anchors)
            if b["method"] in scope
        ]
        if facts
        else []
    )
    logic = {}
    if slices is not None:
        logic["returns"], reductions = link(
            slices, sites, calls, units, anchors, facts, bindings
        )
        bindings.extend(reductions)
        logic["argument_paths"] = argument_paths(logic["returns"], facts, calls)
    if len(snapshot) >= 9:
        logic["collection_schema"] = "akg.collections/1"
    if functions is not None:
        logic["functions"] = dict(schema="akg.functions/1", sites=functions)
    if len(snapshot) >= 11:
        logic["states"] = dict(schema=states.SCHEMA, book=snapshot[10]["book"])
    if len(snapshot) >= 12:
        logic["ordered_rows"] = dict(
            schema=ordered_rows.SCHEMA,
            patterns={
                m: item for m, item in snapshot[11].items() if m in logic["returns"]
            },
        )
    if len(snapshot) >= 8 and snapshot[7] is not None:
        logic["query"] = query_flow.attach(units, calls, logic["returns"], snapshot[7])
    return dict(
        schema="akg.discovery/1",
        **logic,
        **({"operand_sources": bindings} if bindings else {}),
        **({"facts": facts} if facts is not None else {}),
        coverage="explicit_static_only",
        executable=False,
        artifacts=artifacts,
        classes=classes,
        anchors=anchors,
        external=sorted(external),
        calls=calls,
        units=units,
        gaps=gaps,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("application", type=Path)
    parser.add_argument("--dep", action="append", default=[], type=Path)
    parser.add_argument("--anchor", action="append", default=[])
    parser.add_argument("--anchors", type=Path, help="one full JVM signature per line")
    parser.add_argument("--external", action="append", default=[])
    args = parser.parse_args()
    try:
        anchors = args.anchor
        if args.anchors:
            anchors.extend(args.anchors.read_text().splitlines())
        report = discover(args.application, args.dep, anchors, args.external)
    except (ValueError, OSError, BadZipFile, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return (
        0
        if report["units"]
        and not any(g["kind"] != "dynamic_site" for g in report["gaps"])
        else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())
