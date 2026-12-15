"""In-process installation of redacted observations. Never import a supplied report as a grant."""

from contextlib import closing
import json

from akg.knowledge import digest
from workbench.catalog_links import imported_catalogs
from workbench.drafts import Drafts
from workbench import observations
from workbench.scan import binding
from .fixture import check


def install(directory, layers, records):
    check((directory / "drafts.sqlite3").is_file() and records, "no matching drafts")
    fixtures = {env.revision: env for env in layers.values()}
    inserted = 0
    with closing(Drafts(directory).connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        imports = imported_catalogs(db)
        db.execute("""CREATE TABLE IF NOT EXISTS runtime_observations (
                draft TEXT NOT NULL, report TEXT NOT NULL, source TEXT NOT NULL,
                revision TEXT NOT NULL UNIQUE, payload TEXT NOT NULL)""")
        for item in records:
            key = item["draft"]
            ref = item["report"]
            env = fixtures[ref]
            raw = db.execute(
                "SELECT document FROM drafts WHERE id=?", (key,)
            ).fetchone()
            check(
                raw and key in imports and imports[key][0] == ref,
                "missing target draft",
            )
            doc = json.loads(raw[0])
            bound = binding(key, doc, imports[key])
            check(
                bound and bound[0] == item["namespace"], "changed draft or tool binding"
            )
            inference = imports[key][2]
            refs = {(e["project"], e["ref"]) for e in doc["knowledge"]["evidence"]}
            check(
                {("AKG-LLM", inference["audit"]), ("AKG-Catalog", inference["catalog"])}
                <= refs,
                "missing review evidence",
            )
            ir = next(
                u["logic"]
                for u in env.program["units"]
                if u["logic"]["entry"] == item["entry"]
            )
            check(
                observations.consistent(
                    item, env.report, bound[1], ir, inference["metric_check"]
                ),
                "observation scope mismatch",
            )
            revision = digest(item)
            prior = db.execute(
                "SELECT payload FROM runtime_observations WHERE revision=?", (revision,)
            ).fetchone()
            if prior:
                check(
                    digest(json.loads(prior[0])) == revision, "corrupt prior evidence"
                )
                continue
            db.execute(
                "INSERT INTO runtime_observations VALUES (?,?,?,?,?)",
                (
                    key,
                    ref,
                    item["source"]["kind"],
                    revision,
                    json.dumps(item, ensure_ascii=False),
                ),
            )
            inserted += 1
    return inserted
