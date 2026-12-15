"""Export an explicit workbench namespace as prior hypotheses for this exact report."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from .contextual import digest, prior_units


def reviewed_fields(report, unit, index, revision, knowledge, inference):
    from workbench.expressions import unit_view

    ref = digest(report)
    view = unit_view(report, unit, ref, inference.get("source_hints", []))
    eligible = {}
    for tree in view["trees"]:
        for variable, source in tree.get("sources", {}).items():
            for hint in source["catalog"]:
                for field in hint["fields"]:
                    eligible[
                        source["review_id"],
                        hint["catalog"],
                        hint["term"] + " · " + field,
                    ] = dict(
                        id=index,
                        method=unit["evidence_methods"].index(tree["method"]),
                        offset=tree["offset"],
                        operand=variable,
                        term=hint["term"],
                        field=field,
                        catalog=hint["catalog"],
                        revision=revision,
                    )
    seen = set()
    for item in knowledge["evidence"]:
        if item["project"] != "AKG-Operand":
            continue
        key = item["item"], item["ref"], item["scope"]
        if key not in eligible or item["item"] in seen:
            raise ValueError("duplicate or stale operand choice")
        seen.add(item["item"])
        yield eligible[key]


def export(report, directory, namespace, *, fields=False):
    uri = (directory / "drafts.sqlite3").resolve().as_uri() + "?mode=ro"
    ref = digest(report)
    rows = []
    reviews = []
    with closing(sqlite3.connect(uri, uri=True)) as db:
        for index, unit in enumerate(report["units"]):
            entry = unit["entry"]
            key = digest([namespace, entry, ref])[:32]
            row = db.execute(
                """SELECT d.revision,d.document,i.note FROM drafts d
                JOIN discovery_imports i ON d.id=i.draft WHERE d.id=? AND i.revision=?""",
                (key, ref),
            ).fetchone()
            if not row:
                continue
            revision, doc, note = row[0], json.loads(row[1]), json.loads(row[2])
            k = doc["knowledge"]
            if not note:
                continue
            if (
                digest(doc) != revision
                or k["unit"] != namespace + "-" + digest(entry)[:16]
                or not any(
                    e["ref"] == ref and e["item"] == entry for e in k["evidence"]
                )
            ):
                raise ValueError("draft evidence changed")
            if fields:
                reviews.extend(
                    reviewed_fields(
                        report, unit, index, revision, k, note.get("inference", {})
                    )
                )
            if "inference" in note and note["inference"]["decision"] != "suggest":
                continue
            rows.append(
                dict(
                    entry=entry,
                    title=k["title"].removeprefix("待审 · "),
                    revision=revision,
                )
            )
    if not rows and not reviews:
        raise ValueError("no named candidates for this report and namespace")
    prior = dict(report=ref, units=rows)
    if reviews:
        prior["fields"] = reviews
    prior_units(report, prior)
    return prior


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--draft-dir", type=Path, required=True)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--fields", action="store_true")
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                export(
                    json.loads(args.report.read_text()),
                    args.draft_dir,
                    args.namespace,
                    fields=args.fields,
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
    except (OSError, ValueError, sqlite3.Error, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
