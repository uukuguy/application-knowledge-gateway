"""Separate conditional interface routes from explicit JVM call evidence."""

from collections import defaultdict

from .discover import closure, implementations, owner


def conditional_paths(application, sdk, rows):
    artifacts, classes, methods, sites, _ = application[:5]
    facts = application[5] if len(application) >= 6 else None
    alternatives = implementations(facts)
    contracts = sdk[1].keys() | {
        g["owner"] for g in sdk[4] if g["kind"] == "duplicate_class"
    }
    anchors = {
        r["signature"] for r in rows if r["reason"] in {"unreached", "review_required"}
    }
    roots = {
        m
        for m in methods
        if classes[owner(m)]["artifact"] == 0 and owner(m) not in contracts
    }
    forward, reverse = defaultdict(set), defaultdict(set)
    dispatches = defaultdict(list)
    for i, site in enumerate(sites):
        src, dst = site["caller"], site["callee"]
        if owner(src) in contracts:
            continue
        if dst not in anchors and (owner(dst) in contracts or dst not in methods):
            continue
        forward[src].add(dst)
        reverse[dst].add(src)
        if dst not in anchors and "abstract" in methods[dst]:
            dispatches[dst].append(i)
    # No type inference by suffix, method name, field type or package prefix.
    # Links exist only in these private reachability sets, never in a scan or report.
    strict = closure(roots, forward)
    for declaration in dispatches:
        for method in alternatives.get(declaration, ()):
            flags = set(methods[method])
            if (
                owner(method) in contracts
                or "public" not in flags
                or flags.intersection(
                    {"abstract", "static", "native", "private", "protected"}
                )
            ):
                continue
            forward[declaration].add(method)
            reverse[method].add(declaration)
    possible = closure(roots, forward)
    reached = {
        sig: [idx for idx in ids if sites[idx]["caller"] in possible]
        for sig, ids in dispatches.items()
    }
    reached = {sig: ids for sig, ids in reached.items() if ids}
    result = dict(
        schema="akg.dispatch-hints/1",
        implementation_facts=facts is not None,
        entries=[],
        interfaces=[],
        calls=[],
        anchors=[],
        observed_at_runtime=False,
        executable=False,
    )
    if not reached:
        return result

    # Invert once per potentially reached service. Cycles terminate without
    # enumerating the Cartesian product of independently injected implementations.
    sources = defaultdict(set)
    for anchor in sorted(anchors & possible):
        for method in closure([anchor], reverse) & possible:
            sources[method].add(anchor)
    active = set(sources)
    used = set()
    for sig, ids in sorted(reached.items()):
        choices = []
        for method in sorted(forward[sig]):
            info = classes[owner(method)]
            choices.append(
                dict(
                    method=method,
                    class_sha256=info["sha256"],
                    artifact_sha256=artifacts[info["artifact"]]["sha256"],
                    possible_anchors=sorted(sources.get(method, ())),
                )
            )
        used.update(ids)
        result["interfaces"].append(
            dict(declaration=sig, sites=ids, alternatives=choices, selected=None)
        )
    through = active & reached.keys()
    result["anchors"] = sorted({a for m in through for a in sources[m]})
    if through:
        upstream = closure(through, reverse) & active
        for entry in sorted(upstream):
            if (
                entry not in strict
                or entry not in methods
                or "public" not in methods[entry]
                or "abstract" in methods[entry]
                or entry.endswith(")V")
            ):
                continue
            parents = reverse[entry] & active
            if parents and not any(m.endswith(")V") and ".<" not in m for m in parents):
                continue
            scope = closure([entry], forward)
            via = sorted(scope & through)
            result["entries"].append(
                dict(
                    entry=entry,
                    interfaces=via,
                    conditional_anchors=sorted({a for m in via for a in sources[m]}),
                    status="unresolved_dispatch",
                )
            )
        # Paths can share explicit edges. Keep the original package indices, not
        # discovery indices or invented bytecode locations for virtual choices.
        relevant = upstream | (closure(through, forward) & active)
        used.update(
            i
            for i, s in enumerate(sites)
            if s["caller"] in relevant and s["callee"] in relevant
        )
    result["calls"] = [dict(site=i, **sites[i]) for i in sorted(used)]
    return result
