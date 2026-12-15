"""Reproduce an existing inference and attach a separately sourced metadata comparison."""

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

from akg.knowledge import digest
from workbench import catalog_review
from workbench.catalog_links import catalog_links, imported_catalogs
from workbench.scan import binding
from . import metrics, semantic


def attach(db, draft, bound, projection, previous):
    old = db.execute(
        "SELECT scope,projection,revision FROM catalog_reviews WHERE draft=? ORDER BY seq DESC LIMIT 1",
        (draft,),
    ).fetchone()
    revision = digest([draft, bound, projection])
    if old:
        if tuple(old) == (bound, projection, revision):
            return 0
        if (
            old[0] != bound
            or old[1] != previous
            or old[2] != digest([draft, bound, previous])
        ):
            raise ValueError(
                "stale scope or conflicting catalog, check the previous projection"
            )
    db.execute(
        "INSERT INTO catalog_reviews(draft,scope,projection,revision) VALUES (?,?,?,?)",
        (draft, bound, projection, revision),
    )
    return 1


def install(directory, namespace, report, audit, catalog, snapshot, previous=None):
    catalog_review.validate(snapshot)
    if previous and not catalog_review.HEX.fullmatch(previous):
        raise ValueError("expected the prior projection SHA-256")
    ref, projection = digest(report), digest(snapshot)
    _, notes = semantic.annotations(report, audit, catalog)
    expected = digest(metrics.verify(report, catalog, audit["metric_inputs"]))
    path = directory / "drafts.sqlite3"
    with (
        closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)) as db,
        db,
    ):
        db.execute("BEGIN IMMEDIATE")
        imports = imported_catalogs(db)
        db.execute("""CREATE TABLE IF NOT EXISTS catalog_projections (
            revision TEXT PRIMARY KEY, payload TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS catalog_reviews (
            seq INTEGER PRIMARY KEY, draft TEXT NOT NULL, scope TEXT NOT NULL,
            projection TEXT NOT NULL, revision TEXT NOT NULL)""")
        db.execute(
            "CREATE INDEX IF NOT EXISTS catalog_drafts ON catalog_reviews(draft,seq)"
        )
        db.execute(
            "INSERT OR IGNORE INTO catalog_projections VALUES (?,?)",
            (projection, json.dumps(snapshot, ensure_ascii=False)),
        )
        raw = db.execute(
            "SELECT payload FROM catalog_projections WHERE revision=?", (projection,)
        ).fetchone()
        if digest(json.loads(raw[0])) != projection:
            raise ValueError("corrupt stored catalog projection")
        inserted = existing = 0
        groups, fields = Counter(), Counter()
        for unit in report["units"]:
            entry = unit["entry"]
            key = digest([namespace, entry, ref])[:32]
            row = db.execute(
                "SELECT document FROM drafts WHERE id=?", (key,)
            ).fetchone()
            if not row:
                continue
            doc = json.loads(row[0])
            imported = imports.get(key)
            if (
                not imported
                or imported[0] != ref
                or binding(key, doc, imported) != (namespace, unit)
            ):
                raise ValueError("draft or tool revision no longer matches the scan")
            inference = imported[2]
            check = inference.get("metric_check")
            if (
                not check
                or check["revision"] != expected
                or any(inference.get(k) != v for k, v in notes[entry].items())
            ):
                raise ValueError(
                    "inference or synthetic check does not match the imported evidence"
                )
            review = catalog_review.compare(
                snapshot, catalog_links(key, doc["knowledge"], imported)
            )
            if not review:
                continue
            bound = catalog_review.scope(key, ref, inference)
            if not bound:
                raise ValueError("no matching data evidence")
            added = attach(db, key, bound, projection, previous)
            inserted += added
            existing += 1 - added
            for group in review["groups"]:
                groups[group["status"]] += 1
                for obj in group["alternatives"]:
                    fields.update(field["status"] for field in obj["fields"])
        if not inserted and not existing:
            raise ValueError("no matching imported draft with observed columns")
    return dict(
        projection=projection,
        inserted=inserted,
        existing=existing,
        groups=dict(groups),
        fields=dict(fields),
        executable=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "audit", "catalog", "snapshot", "draft-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--previous")
    args = parser.parse_args()
    try:

        def read(path):
            return json.loads(path.read_text(encoding="utf-8"))

        if args.snapshot.stat().st_size > 8 * 1024 * 1024:
            raise ValueError("catalog projection too large")
        print(
            json.dumps(
                install(
                    args.draft_dir,
                    args.namespace,
                    read(args.report),
                    read(args.audit),
                    read(args.catalog),
                    read(args.snapshot),
                    args.previous,
                )
            )
        )
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        sqlite3.Error,
        RecursionError,
    ) as exc:
        print("Catalog comparison stopped:", exc, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
