"""Compare static operator definitions across replayed, synthetic scan packages."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from akg.knowledge import digest
from .distill import read, recover
from .logic import replay_source

INPUT = "akg.operator-scans/1"
FILES = ("package", "report", "catalog", "rows", "dictionary")


def require(condition, message="invalid comparison index"):
    if not condition:
        raise ValueError(message)


def verified_files(base, item):
    """Resolve inputs only in the selected transfer directory. Never follow a code path."""
    require(isinstance(item, dict) and set(item) == {*FILES, "sha256"})
    files = {}
    for name in FILES:
        value = item[name]
        require(isinstance(value, str) and value and not Path(value).is_absolute())
        path = (base / value).resolve(strict=True)
        require(path.is_relative_to(base) and path.is_file())
        files[name] = path
    report = json.loads(read(files["report"]))
    replay_source(report, read(files["package"]), item["sha256"])
    catalog, rows, dictionary = (
        json.loads(read(files[k], 4 << 20)) for k in ("catalog", "rows", "dictionary")
    )
    result = recover(report, catalog, dict(rows=rows, dictionary=dictionary))
    refs = dict(
        report=result["report"],
        package=report["package_sha256"],
        catalog=digest(catalog),
        rows=digest(rows),
        dictionary=digest(dictionary),
    )
    return report, result, refs


def describe(report, result, refs):
    gaps = Counter(row["kind"] for row in report["gaps"])
    return dict(
        **refs,
        root=report["artifacts"][0]["sha256"],
        anchors=report["anchors"],
        gaps=dict(gaps),
        incomplete=any(kind != "dynamic_site" for kind in gaps),
        candidates=len(result["candidates"]),
        unselected=result["unselected"],
    )


def source(report, candidate, scan):
    evidence = candidate["evidence"]
    entry = evidence["entry"]
    owner = entry.split(".", 1)[0]
    cls = report["classes"][owner]
    return dict(
        scan=scan,
        revision=candidate["revision"],
        entry=entry,
        owner=owner,
        class_sha256=cls["sha256"],
        artifact=report["artifacts"][cls["artifact"]]["sha256"],
        reader=evidence["source"],
        anchor=evidence["anchor"],
        path=evidence["path"],
        offset=evidence["offset"],
        implementation=evidence["implementation"],
        form="loop" if "loop" in evidence else "stream",
    )


def evidence_summary(definition, sources, receipts, conflicts):
    """Class names count distinct callers. Code and archive revisions count separately."""
    scans = {s["scan"] for s in sources}
    owners = {s["owner"] for s in sources}
    entries = {s["entry"] for s in sources}
    builds = {(s["class_sha256"], s["entry"]) for s in sources}
    complete = {s["owner"] for s in sources if not receipts[s["scan"]]["incomplete"]}
    if builds.intersection(conflicts):
        status = "binding_conflict"
    elif len(complete) >= 2:
        status = "multiple_callers"
    elif len(owners) >= 2 or not complete:
        status = "incomplete_coverage"
    elif len(entries) >= 2:
        status = "same_caller"
    else:
        status = "single_entry"
    return dict(
        **definition,
        status=status,
        scans=len(scans),
        packages=len({receipts[k]["package"] for k in scans}),
        callers=len(owners),
        complete_callers=len(complete),
        entries=len(entries),
        entry_builds=len(builds),
        readers=sorted({s["reader"] for s in sources}),
        forms=sorted({s["form"] for s in sources}),
        sources=sorted(sources, key=lambda x: (x["entry"], x["scan"])),
        executable=False,
        published=False,
    )


def compare(index):
    index = index.resolve(strict=True)
    require(index.is_file())
    data = json.loads(read(index, 1 << 20))
    require(
        isinstance(data, dict)
        and set(data) == {"schema", "scans"}
        and data["schema"] == INPUT
        and isinstance(data["scans"], list)
        and 1 <= len(data["scans"]) <= 64
    )
    inputs = data["scans"]
    receipts, definitions = {}, {}
    matches, roles = defaultdict(list), defaultdict(set)
    for number, item in enumerate(inputs, start=1):
        try:
            report, result, refs = verified_files(index.parent, item)
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            AttributeError,
            RecursionError,
        ) as exc:
            raise ValueError(
                f"scan {number}: check package, SHA, report and field contracts"
            ) from exc
        scan = digest(refs)
        if scan in receipts:
            continue
        receipts[scan] = describe(report, result, refs)
        for candidate in result["candidates"]:
            operator = candidate["operator"]
            definitions[operator] = {
                k: candidate[k]
                for k in ("operator", "definition", "calculation", "roles")
            }
            item = source(report, candidate, scan)
            matches[operator].append(item)
            roles[item["class_sha256"], item["entry"]].add(operator)
    conflicts = {key for key, values in roles.items() if len(values) > 1}
    return dict(
        schema="akg.operator-comparison/1",
        synthetic=True,
        source_check="replayed",
        executable=False,
        published=False,
        inputs=len(inputs),
        duplicates=len(inputs) - len(receipts),
        scans=receipts,
        conflicts=[
            dict(class_sha256=sha, entry=entry, operators=sorted(roles[sha, entry]))
            for sha, entry in sorted(conflicts)
        ],
        groups=[
            evidence_summary(definitions[k], matches[k], receipts, conflicts)
            for k in sorted(matches)
        ],
    )


def caller_scope(comparison):
    """Repackaging or changing scan options does not create a new caller."""
    roots = {r["root"] for r in comparison["scans"].values()}
    owners = {s["owner"] for g in comparison["groups"] for s in g["sources"]}
    owners.update(
        row["entry"].split(".", 1)[0]
        for scan in comparison["scans"].values()
        for row in scan["unselected"]
    )
    return roots, owners


def complete_sources(comparison, group):
    return [
        dict(
            report=comparison["scans"][source["scan"]]["report"],
            entry=source["entry"],
            owner=source["owner"],
            revision=source["revision"],
            reader=source["reader"],
        )
        for source in group["sources"]
        if not comparison["scans"][source["scan"]]["incomplete"]
    ]


def nominate(basis):
    """Use recurrence as a hypothesis without ranking by method names or MCP templates."""
    candidates, deferred = [], []
    for group in basis["groups"]:
        if group["status"] != "multiple_callers":
            deferred.append(dict(operator=group["operator"], reason=group["status"]))
            continue
        candidates.append(
            dict(
                operator=group["operator"],
                definition=group["definition"],
                roles=group["roles"],
                sources=complete_sources(basis, group),
            )
        )
    return dict(
        basis=digest(basis),
        candidates=candidates,
        deferred=deferred,
        executable=False,
        published=False,
    )


def assess_holdout(scans, holdout):
    """Fix the proposals before reading the independently supplied comparison set."""
    basis = compare(scans)
    proposal = nominate(basis)
    proposal_sha = digest(proposal)
    other = compare(holdout)
    roots, owners = caller_scope(basis)
    other_roots, other_owners = caller_scope(other)
    require(
        roots.isdisjoint(other_roots) and owners.isdisjoint(other_owners),
        "holdout overlap: use different root artifacts and business entry classes",
    )
    held = {group["operator"]: group for group in other["groups"]}
    incomplete = sum(r["incomplete"] for r in other["scans"].values())
    results, entries = [], set()
    for candidate in proposal["candidates"]:
        key = candidate["operator"]
        group = held.get(key)
        matches = []
        if not group:
            status = "incomplete_coverage" if incomplete else "no_static_match"
        elif group["status"] == "binding_conflict":
            status = "binding_conflict"
        elif not (matches := complete_sources(other, group)):
            status = "incomplete_coverage"
        else:
            status = "new_caller_match"
            entries.update(s["entry"] for s in matches)
        shared = {s["reader"] for s in candidate["sources"]} & {
            s["reader"] for s in matches
        }
        results.append(
            dict(
                operator=key,
                status=status,
                sources=matches,
                shared_readers=sorted(shared),
            )
        )
    return dict(
        schema="akg.operator-holdout/1",
        synthetic=True,
        proposal=proposal,
        proposal_sha256=proposal_sha,
        holdout=digest(other),
        incomplete_scans=incomplete,
        unselected_entries=len(
            {r["entry"] for c in other["scans"].values() for r in c["unselected"]}
        ),
        results=results,
        matched_definitions=sum(r["status"] == "new_caller_match" for r in results),
        matched_entries=len(entries),
        runtime_verified=False,
        executable=False,
        published=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scans", type=Path, required=True)
    parser.add_argument(
        "--holdout",
        type=Path,
        help="disjoint scan manifest for a static recurrence test",
    )
    args = parser.parse_args()
    try:
        result = (
            assess_holdout(args.scans, args.holdout)
            if args.holdout
            else compare(args.scans)
        )
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
