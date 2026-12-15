"""Stage only the fixed fixture's replayed model outputs. No publication or live replacement."""

from akg.knowledge import digest
from analyzer import contextual, semantic, logic
from analyzer.store import _save_projection
from .guard import check

LEVELS = ("未评估", "低", "较高", "极高", "确定完备")


def observed(cases):
    successes = [c["result"] for c in cases if c["outcome"] == "returned"]
    labels = {
        "number": "数值解析异常",
        "guard": "守卫异常",
        "index": "索引异常",
        "null": "空值异常",
    }
    errors = [labels[c["outcome"]] for c in cases if c["outcome"] != "returned"]
    return dict(
        正常返回次数=len(successes), 不同返回值组数=len(set(successes)), 异常=errors
    )


def combine(first, second):
    downgrade = LEVELS.index(second["grade"]) < LEVELS.index(first["grade"])
    return dict(
        grade=first["grade"] if downgrade else second["grade"],
        prior=first,
        latest=second,
        review_required=downgrade
        or first["role"] != second["role"]
        or "冲突" in second["axes"],
    )


def stage(
    env,
    out,
    raw,
    audits,
    request,
    first,
    second,
    pairs,
    decisions,
    snapshot,
    boundaries,
    *,
    namespace="goas-discovery",
    observations=None,
    window=None,
):
    report = env.report
    package = logic.replay_source(report, raw, report["package_sha256"])
    ref = digest(report)
    catalog = contextual.project_catalog(env.catalog)
    data = semantic.contextual_data(report, "", True)
    catalog_ref = digest(env.catalog)
    audit = digest(audits)
    notes = {}
    details = {}
    for i, unit in enumerate(report["units"]):
        entry = unit["entry"]
        hits = contextual.hits(data, data["candidates"][i], catalog)
        hints = [
            dict(
                term=k,
                catalog=catalog_ref,
                label=catalog[k]["label"],
                fields=catalog[k]["fields"],
                sites=v,
            )
            for k, v in hits.items()
        ]
        scoped = request["items"][i].get("bus_hypotheses", [])
        if scoped and all("object_reviews" in h for h in scoped):
            for hint in hints:
                matches = [h for h in scoped if h.get("term") == hint["term"]]
                check({h["site"] for h in matches} == set(hint["sites"]), "bus read scope")
                # Field labels are candidate evidence only. Never populate verified metrics.
                hint["fields"] = sorted({
                    "指标 " + m["name"] for h in matches for m in h["metrics"]
                })
        x, y = first[i], second[i]
        check(
            x["id"] == y["id"] == i and snapshot["units"][i]["logic"]["entry"] == entry,
            "wrong result binding",
        )
        evidence = snapshot["units"][i]
        seen = [
            dict(
                peer=p["right"] if p["left"] == i else p["left"],
                decision=d["decision"],
                basis=d["basis"],
            )
            for p, d in zip(pairs["items"], decisions, strict=True)
            if i in (p["left"], p["right"])
        ]
        assessment = dict(
            **combine(x, y),
            comparison=seen,
            calls=request["items"][i]["outside_calls"],
            audit=audit,
            clauses=len(evidence["logic"]["clauses"]),
            cases=len(evidence["samples"]),
            facts=observed([s["observation"] for s in evidence["samples"]]),
            contrasts=[c["kind"] for c in evidence["contrasts"]],
            directions=sum(
                bool(v) for b in evidence["branches"].values() for v in b.values()
            ),
            available=2 * len(evidence["branches"]),
            snapshot=digest(snapshot),
        )
        if observations is not None:
            probes = observations[i]["probes"]
            check(observations[i]["id"] == i, "wrong trial entry")
            assessment.update(
                cases=len(probes),
                facts=observed(
                    [dict(outcome="returned", result=p["result"]) for p in probes]
                ),
                control_digest=digest(probes),
                frame_evidence=observations[i].get("frame_evidence", []),
                window=window,
            )
        if boundaries is not None:
            assessment["boundaries"] = [b for b in boundaries if b["unit"] == i]
        if any(c["decision"] != "distinct" for c in seen) or y["role"] != "unit":
            assessment["review_required"] = True
        notes[entry] = dict(
            title=y["hypothesis"], question=y["gap"], site_ids=unit["site_ids"]
        )
        details[entry] = dict(
            model=audits["static"]["model"],
            audit=audit,
            catalog=catalog_ref,
            masked=True,
            context_chars=0,
            decision="suggest",
            basis=y["basis"],
            question=y["gap"],
            unknowns=[y["gap"]],
            site_ids=unit["site_ids"],
            source_hints=hints,
            hints=[],
            discovery_review=assessment,
        )
    return _save_projection(
        report,
        out / "stage",
        namespace,
        dict(report=ref, notes=notes),
        details,
        package,
        None,
    )


def attach_boundaries(directory, report, audits, boundaries):
    """Append replayed model evidence only to untouched imports of the same three passes."""
    from contextlib import closing
    import json
    import sqlite3
    from workbench.discovery_review import bound

    ref = digest(report)
    original = digest({k: audits[k] for k in ("static", "supplement", "pairs")})
    check(boundaries is not None and len(audits) == 5, "require both operator passes")
    path = (directory / "drafts.sqlite3").resolve()
    added = 0
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS discovery_boundaries (
            draft TEXT, initial TEXT, audit TEXT, evidence TEXT, PRIMARY KEY(draft, initial))""")
        for index, unit in enumerate(report["units"]):
            entry = unit["entry"]
            key = digest(["goas-discovery", entry, ref])[:32]
            row = db.execute(
                """SELECT i.initial,i.note,d.document FROM discovery_imports i
                JOIN drafts d ON d.id=i.draft AND d.revision=i.initial
                WHERE i.draft=? AND i.revision=?""",
                (key, ref),
            ).fetchone()
            check(row is not None, "missing or revised draft")
            initial, note, document = row
            doc = json.loads(document)
            inference = json.loads(note)["inference"]
            check(
                digest(doc) == initial
                and inference["audit"] == original
                and bound(inference, doc["knowledge"], entry, ref) is not None,
                "different baseline",
            )
            evidence = dict(
                report=ref,
                entry=entry,
                base=original,
                audit=digest(audits),
                boundaries=[b for b in boundaries if b["unit"] == index],
            )
            stamp = digest([key, initial, evidence])
            saved = db.execute(
                "SELECT audit,evidence FROM discovery_boundaries WHERE draft=? AND initial=?",
                (key, initial),
            ).fetchone()
            if saved:
                check(
                    saved[0] == stamp and json.loads(saved[1]) == evidence,
                    "existing boundary review differs",
                )
                continue
            db.execute(
                "INSERT INTO discovery_boundaries VALUES (?,?,?,?)",
                (key, initial, stamp, json.dumps(evidence)),
            )
            added += 1
    return dict(attached=added, existing=len(report["units"]) - added, executable=False)
