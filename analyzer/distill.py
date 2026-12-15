"""Screen evidence-bound operator candidates. Never generate, register or run application code."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

from akg.knowledge import digest
from workbench.operator_review import Ineligible, projection
from .logic import replay_source, validate
from .metrics import verify


def group(candidates):
    """Share the logical definition while keeping each implementation independently reviewable."""
    grouped = defaultdict(list)
    for candidate in candidates:
        grouped[candidate["operator"]].append(candidate)
    for key, sources in sorted(grouped.items()):
        first = sources[0]
        yield dict(
            operator=key,
            calculation=first["calculation"],
            definition=first["definition"],
            roles=first["roles"],
            sources=[
                dict(
                    entry=s["evidence"]["entry"],
                    report=s["evidence"]["report"],
                    revision=s["revision"],
                )
                for s in sources
            ],
            executable=False,
        )


def checked_metrics(report, catalog, inputs):
    ref = validate(report)
    check = verify(report, catalog, inputs)
    if check["report"] != ref:
        raise ValueError("different report")
    return dict(check, revision=digest(check))


def predicates(report, catalog, inputs):
    """Propose typed expressions, without selecting any service or implementation."""
    from workbench.predicate_use import consumers
    from workbench.scalar_predicate import recover as extract

    check = checked_metrics(report, catalog, inputs)
    candidates = [
        item for unit in report["units"] if (item := extract(report, unit, check))
    ]
    return dict(
        schema="akg.predicate-screening/1",
        report=check["report"],
        units=len(report["units"]),
        candidates=candidates,
        consumers=list(consumers(report, check, candidates)),
        synthetic=True,
        executable=False,
        published=False,
    )


def recover(report, catalog, inputs):
    """Infer supported definitions before consulting any selected implementation."""
    check = checked_metrics(report, catalog, inputs)
    ref = check["report"]
    accepted, others = [], []
    for unit in report["units"]:
        try:
            accepted.append(projection(report, unit, check))
        except Ineligible as gap:
            others.append(dict(entry=unit["entry"], reason=str(gap)))
    return dict(report=ref, candidates=accepted, unselected=others)


def screen(report, catalog, inputs):
    from workbench import selector_template

    result = recover(report, catalog, inputs)
    accepted = result["candidates"]
    return dict(
        schema="akg.operator-screening/1",
        **result,
        template=dict(
            name=selector_template.NAME,
            operator=digest([selector_template.DEFINITION, selector_template.ROLES]),
            matches=[c["revision"] for c in accepted if selector_template.matches(c)],
        ),
        groups=list(group(accepted)),
        synthetic=True,
        executable=False,
        published=False,
    )


def read(path, limit=64 << 20):
    with path.open("rb") as fp:
        raw = fp.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("oversized input")
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("report", "package", "catalog", "rows", "dictionary"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--sha", required=True)
    parser.add_argument(
        "--predicates", action="store_true", help="inspect scalar subexpressions only"
    )
    args = parser.parse_args()
    try:
        report = json.loads(read(args.report))
        replay_source(report, read(args.package), args.sha)
        catalog, rows, dictionary = (
            json.loads(read(p, 4 << 20))
            for p in (args.catalog, args.rows, args.dictionary)
        )
        review = predicates if args.predicates else screen
        result = review(report, catalog, dict(rows=rows, dictionary=dictionary))
        print(
            json.dumps(
                dict(result, source_check="replayed"),
                ensure_ascii=False,
                sort_keys=True,
                indent=2,
            )
        )
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        RecursionError,
    ):
        print(
            "Operator screening stopped. Verify source, catalog, row and metric revisions.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
