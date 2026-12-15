"""Match replayed scan revisions against fresh, fixed synthetic JVM and MCP trials."""

import argparse
import asyncio
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer.operator_compare import assess_holdout, compare
from workbench import selector_template as template
from . import client, operator_build, reuse
from .fixture import Fixture, check
from .selection import select


async def trials(root):
    """No paths, case data or executable inputs come from the comparison manifest."""
    base = Fixture(root).for_version(6)
    archive = root / "selector.pyz"
    preview = operator_build.package(base, archive)
    proof = preview["proof"]
    # qualify() already compared these exact rows with both the original JVM
    # and the instrumented copy. Run them through the standalone archive too.
    protocol = []
    for payload, target in operator_build.CASES:
        rows = operator_build.as_records(payload)
        protocol.append((dict(lines=rows, voltage_kv=target), select(rows, target)))
    original = await client.verify(archive, preview, protocol)
    other, streams = await reuse.challenge(
        root / "variants", base, archive, preview, focused=True
    )
    loops = other["loops"]
    check(
        proof["operator"] == other["operator"] == loops["operator"]
        and proof["report"] == other["primary"]
        and proof["validation"]["cases"] == len(protocol),
        "different trial definitions",
    )
    return dict(
        name=template.NAME,
        operator=proof["operator"],
        revision=preview["revision"],
        archive=preview["archive"],
        batches=dict(
            original=dict(
                report=proof["report"],
                candidates=[proof["candidate"]],
                cases=len(protocol),
                mcp=original,
                validation=proof["validation"],
            ),
            stream=dict(
                report=other["second"],
                candidates=streams,
                cases=other["cases"],
                mcp=other["mcp"],
                differences=other["differences"],
            ),
            loop=dict(
                report=loops["report"],
                candidates=loops["candidates"],
                cases=loops["cases"],
                mcp=loops["mcp"],
                differences=loops["differences"],
            ),
        ),
    )


def observed(trial):
    """Index only trials produced inside this process for a single preview."""
    result = {}
    check(
        trial["name"] == template.NAME
        and trial["operator"] == digest([template.DEFINITION, template.ROLES]),
        "unexpected template",
    )
    for name, batch in trial["batches"].items():
        invocation = batch["mcp"]
        check(
            all(invocation[k] == trial[k] for k in ("archive", "revision", "name"))
            and invocation["authorized"] is False
            and invocation["confirmed"] == batch["cases"] + 2
            and invocation["rejected"] == 7,
            "mixed operator trials",
        )
        for candidate in batch["candidates"]:
            key = batch["report"], candidate
            check(key not in result, "ambiguous candidate trials")
            result[key] = name
    return result


def selected(group):
    return group["operator"] == digest(
        [template.DEFINITION, template.ROLES]
    ) and template.matches(group)


def review(comparison, trial):
    """A repeated definition may suggest reuse, but never transports a trial result."""
    verified = observed(trial) if trial else {}
    conflicts = {(c["class_sha256"], c["entry"]) for c in comparison["conflicts"]}
    sources = []
    excluded = []
    for group in comparison["groups"]:
        if not selected(group):
            excluded.append(group["operator"])
            continue
        for source in group["sources"]:
            scan = comparison["scans"][source["scan"]]
            batch = verified.get((scan["report"], source["revision"]))
            if (source["class_sha256"], source["entry"]) in conflicts:
                status = "binding_conflict"
            elif scan["incomplete"]:
                status = "incomplete_coverage"
            elif not batch:
                status = "no_matching_trial"
            else:
                status = "matched"
            sources.append(
                dict(
                    scan=source["scan"],
                    report=scan["report"],
                    entry=source["entry"],
                    candidate=source["revision"],
                    status=status,
                    batch=batch if status == "matched" else None,
                )
            )
    matched = [s for s in sources if s["status"] == "matched"]
    return dict(
        schema="akg.operator-scan-trials/1",
        comparison=digest(comparison),
        trial=trial,
        sources=sources,
        status_counts=dict(Counter(s["status"] for s in sources)),
        matched_entries=len({s["entry"] for s in matched}),
        template_entries=len({s["entry"] for s in sources}),
        excluded_operators=excluded,
        synthetic=True,
        executable=False,
        published=False,
    )


def fresh_trial():
    # The fixed runner never receives the manifest or one of its paths.
    with TemporaryDirectory() as tmp:
        return asyncio.run(trials(Path(tmp)))


def run(comparison):
    eligible = any(selected(g) for g in comparison["groups"])
    return review(comparison, fresh_trial() if eligible else None)


def coverage_status(matched, total):
    if not matched:
        return "missing"
    return "all_matched" if matched == total else "partial"


def coverage(sources, verified):
    """A matching caller or class hash cannot substitute for the two exact revisions."""
    check(sources, "missing static sources")
    rows = []
    for source in sources:
        batch = verified.get((source["report"], source["revision"]))
        rows.append(dict(**source, batch=batch))
    matched = sum(row["batch"] is not None for row in rows)
    return dict(
        status=coverage_status(matched, len(rows)), matched=matched, sources=rows
    )


def run_holdout(assessment):
    """Consult the single supported template only after comparing the held-out class."""
    proposal = assessment["proposal"]
    check(digest(proposal) == assessment["proposal_sha256"], "changed proposal")
    candidates = {c["operator"]: c for c in proposal["candidates"]}
    results = []
    trial = None
    for finding in assessment["results"]:
        key, status = finding["operator"], finding["status"]
        candidate = candidates[key]
        result = dict(operator=key, status=status)
        results.append(result)
        if status != "new_caller_match":
            continue
        if not selected(candidate):
            result["status"] = "unsupported_definition"
            continue
        if trial is None:
            trial = fresh_trial()
            verified = observed(trial)
        basis = coverage(candidate["sources"], verified)
        holdout = coverage(finding["sources"], verified)
        result.update(
            basis=basis,
            holdout=holdout,
            status=coverage_status(
                basis["matched"] + holdout["matched"],
                len(basis["sources"]) + len(holdout["sources"]),
            ),
        )
    return dict(
        schema="akg.operator-holdout-trials/1",
        assessment=digest(assessment),
        proposal_sha256=assessment["proposal_sha256"],
        holdout=assessment["holdout"],
        trial=trial,
        results=results,
        status_counts=dict(Counter(r["status"] for r in results)),
        synthetic=True,
        executable=False,
        published=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scans", required=True, type=Path)
    parser.add_argument("--holdout", type=Path, help="disjoint manifest of new callers")
    args = parser.parse_args()
    try:
        result = (
            run_holdout(assess_holdout(args.scans, args.holdout))
            if args.holdout
            else run(compare(args.scans))
        )
    except (OSError, ValueError, RecursionError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
