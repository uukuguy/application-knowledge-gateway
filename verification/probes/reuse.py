"""Challenge one operator on a different synthetic caller and on confounding near matches."""

import asyncio
from collections import Counter
import json
import operator
from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer.distill import screen, group
from . import client, operator_build, variants
from .fixture import Fixture, check


def ordered_result(candidate, rows, target):
    """Evaluate only the typed predicate and its verified column roles."""
    condition, projection = candidate["evidence"]["fields"]
    compare = {
        "eq": operator.eq,
        "ge": operator.ge,
        "gt": operator.gt,
        "le": operator.le,
        "lt": operator.lt,
        "ne": operator.ne,
    }[candidate["definition"]["operation"]]
    return [
        row[projection["column"]]
        for row in rows
        if compare(int(row[condition["column"]]), target)
    ]


async def ordered_experiment(
    folder, base, archive, preview, baseline, streams, *, focused
):
    report, catalog, inputs = variants.scan(folder, base, loops=True, focused=focused)
    result = screen(report, catalog, inputs)
    (selected,) = [s for s in result["groups"] if s["operator"] == baseline["operator"]]
    # Freeze selection before consulting the held-out oracle or the names below.
    names = tuple("abcdefgh")
    methods = [f"variation/LoopFilters.{n}:(I)Ljava/util/List;" for n in names]
    check(
        {s["entry"] for s in selected["sources"]} == set(methods[:2])
        and len(selected["sources"]) == 2
        and result["unselected"]
        == [dict(entry=entry, reason="unresolved_return") for entry in methods[5:]],
        "loop overmerge or incomplete discovery",
    )
    candidates = {s["evidence"]["entry"]: s for s in result["candidates"]}
    groups = list(group([baseline, *streams, *result["candidates"]]))
    (merged,) = [g for g in groups if g["operator"] == baseline["operator"]]
    check(
        len(groups) == 4
        and len(merged["sources"]) == 5
        and len({s["revision"] for s in merged["sources"]}) == 5
        and len({s["report"] for s in merged["sources"]}) == 3
        and candidates[methods[2]]["definition"]["operation"] == "ge"
        and all("loop" in s["evidence"] for s in candidates.values()),
        "lost identity, comparison direction or provenance",
    )
    controls = ("comparison", "quantity", "projection", "distinct", "break", "sort")
    differences = Counter()
    protocol = []
    for target, rows, expected in variants.compare(folder, loops=True):
        check(
            len(expected) == len(names) and expected[0] == expected[1], "loop mismatch"
        )
        for method, oracle in zip(methods[:5], expected[:5], strict=True):
            actual = ordered_result(candidates[method], rows, target)
            check(
                actual == (oracle.split(",") if oracle else []), "typed loop mismatch"
            )
        for kind, oracle in zip(controls, expected[2:], strict=True):
            differences[kind] += int(oracle != expected[0])
        lines = [dict(line_id=row[0], voltage_kv=int(row[1])) for row in rows]
        protocol.append(
            (
                dict(lines=lines, voltage_kv=target),
                expected[0].split(",") if expected[0] else [],
            )
        )
    check(len(protocol) == 48 and all(differences.values()), "ineffective loop control")
    invocation = await client.verify(archive, preview, protocol)
    return dict(
        schema="akg.ordered-reuse/1",
        report=result["report"],
        package=report["package_sha256"],
        operator=merged["operator"],
        candidates=sorted(s["revision"] for s in selected["sources"]),
        typed=len(candidates),
        cases=len(protocol),
        differences=dict(differences),
        mcp=invocation,
        executable=False,
        published=False,
    )


async def experiment(folder, base, archive, preview):
    result, _ = await challenge(folder, base, archive, preview, focused=False)
    return result


async def challenge(folder, base, archive, preview, *, focused):
    """Bind candidates before running the fixed oracle, retaining the requested scope."""
    report, catalog, inputs = variants.scan(folder, base, focused=focused)
    check(not report.get("operand_sources"), "foreign operand escaped")
    result = screen(report, catalog, inputs)
    baseline = operator_build.check_candidate(base)
    selected = [s for s in result["groups"] if s["operator"] == baseline["operator"]]
    check(
        len(selected) == 1 and preview["proof"]["operator"] == baseline["operator"],
        "wrong operator selected",
    )
    # The following names belong only to the held-out test key, after selection.
    names = ("a", "b", "circuits", "c", "d", "e")
    signatures = [f"variation/VariantFilters.{m}:(I)Ljava/lang/String;" for m in names]
    check(
        {s["entry"] for s in selected[0]["sources"]} == set(signatures[:2]),
        "missed or overmerged candidates",
    )
    check(
        result["unselected"]
        == [{"entry": signatures[-1], "reason": "unresolved_return"}],
        "unverified distinct",
    )
    groups = list(group([baseline, *result["candidates"]]))
    check(
        len(groups) == 4 and sum(len(g["sources"]) for g in groups) == 6,
        "different roles or predicate merged",
    )
    merged = next(g for g in groups if g["operator"] == baseline["operator"])
    check(len({s["revision"] for s in merged["sources"]}) == 3, "lost revisions")
    alias = next(
        s for s in result["candidates"] if s["evidence"]["entry"] == signatures[4]
    )
    check(
        alias["calculation"] == baseline["calculation"]
        and alias["operator"] != baseline["operator"],
        "alternate ID mistaken for original",
    )
    changes = Counter()
    protocol = []
    for k, raw, expected in variants.compare(folder):
        check(
            len(expected) == len(names) and expected[0] == expected[1],
            "two implementations differ",
        )
        for name, value in zip(names[2:], expected[2:], strict=True):
            changes[name] += int(value != expected[0])
        lines = [dict(line_id=r[0], voltage_kv=int(r[1])) for r in raw]
        protocol.append(
            (
                dict(lines=lines, voltage_kv=k),
                expected[0].split(",") if expected[0] else [],
            )
        )
    check(
        len(protocol) == 24 and all(changes[n] > 0 for n in names[2:]),
        "ineffective control",
    )
    invocation = await client.verify(archive, preview, protocol)
    receipt = dict(
        schema="akg.synthetic-reuse/2",
        loops=await ordered_experiment(
            folder / "ordered",
            base,
            archive,
            preview,
            baseline,
            result["candidates"],
            focused=focused,
        ),
        primary=base.revision,
        second=digest(report),
        sources=len(merged["sources"]),
        selected=len(selected[0]["sources"]),
        groups=len(groups),
        operator=merged["operator"],
        cases=len(protocol),
        differences=dict(
            zip(
                ("comparison", "quantity", "projection", "distinct"),
                (changes[n] for n in names[2:]),
                strict=True,
            )
        ),
        mcp=invocation,
        published=False,
        executable=False,
    )
    return receipt, sorted(s["revision"] for s in selected[0]["sources"])


def main():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "original").mkdir()
        base = Fixture(root / "original").for_version(6)
        archive = root / "preview.pyz"
        preview = operator_build.package(base, archive)
        print(
            json.dumps(
                asyncio.run(experiment(root / "variant", base, archive, preview)),
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
