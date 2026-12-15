"""Bind only synthetic comparisons to exact report, draft and rule revisions."""

from contextlib import closing
import json

from akg.knowledge import digest
from analyzer.logic import derive
from workbench.claims import trial_counts
from workbench.drafts import Drafts
from workbench.scan import matches


def receipt(ir, namespace, fixture, suite, cases):
    trial = dict(
        schema="akg.synthetic-trial/1",
        fixture=fixture,
        suite=suite,
        draft=digest([namespace, ir["entry"], ir["report"]])[:32],
        report=ir["report"],
        entry=ir["entry"],
        observed=ir["observed"],
        cases=[
            dict(id=digest(args), expected=digest(expected), actual=digest(actual))
            for args, expected, actual in cases
        ],
        executable=False,
    )
    if not trial_counts(ir, trial):
        raise ValueError("invalid fixture trial")
    return trial


def install(directory, namespace, report, records):
    """One transaction, append only. Never update the drafts or confer authority."""
    ref = digest(report)
    path = directory / "drafts.sqlite3"
    if not path.is_file():
        raise ValueError(
            "import the matching synthetic report before installing a trial"
        )
    units = {u["entry"]: u for u in report["units"]}
    rules = {u["logic"]["entry"]: u["logic"] for u in derive(report)["units"]}
    if not records or len({t["entry"] for t in records}) != len(records):
        raise ValueError("no matching unique trial entries")
    inserted = 0
    with closing(Drafts(directory).connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS synthetic_trials (
            draft TEXT PRIMARY KEY, report TEXT NOT NULL, revision TEXT NOT NULL, payload TEXT NOT NULL)""")
        for trial in records:
            entry = trial["entry"]
            if entry not in units or not trial_counts(rules[entry], trial):
                raise ValueError("no matching observed rules for this trial")
            unit = units[entry]
            key = digest([namespace, unit["entry"], ref])[:32]
            row = db.execute(
                """SELECT d.document, e.report FROM drafts d
                JOIN discovery_imports i ON i.draft=d.id JOIN discovery_evidence e ON e.revision=i.revision
                WHERE d.id=? AND i.revision=?""",
                (key, ref),
            ).fetchone()
            if (
                not row
                or digest(json.loads(row[1])) != ref
                or not matches(json.loads(row[0]), report, unit, namespace)
                or trial["entry"] != unit["entry"]
                or trial["draft"] != key
                or trial["report"] != ref
                or trial["executable"] is not False
            ):
                raise ValueError("no matching review draft, report or tool version")
            stored = db.execute(
                "SELECT revision,payload FROM synthetic_trials WHERE draft=?", (key,)
            ).fetchone()
            revision = digest(trial)
            if stored:
                if stored[0] != revision or digest(json.loads(stored[1])) != revision:
                    raise ValueError("conflicting synthetic trial")
                continue
            db.execute(
                "INSERT INTO synthetic_trials VALUES (?,?,?,?)",
                (key, ref, revision, json.dumps(trial)),
            )
            inserted += 1
    return inserted
