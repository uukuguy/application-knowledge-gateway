"""Compare explicitly used fixture columns with a separate, bounded metadata snapshot."""

import json
import re
import unicodedata

from akg.knowledge import digest

HEX = re.compile(r"[a-f0-9]{64}")
LABEL = re.compile(r"[\w .()（）、/\-]{1,96}")
OBJECT = re.compile(r"[a-z][a-z0-9_]{0,63}")
TYPES = {"text", "integer", "decimal", "date", "other"}
REFERENCES = {"none", "code", "key", "unresolved"}


def require(ok):
    if not ok:
        raise ValueError("invalid catalog projection or scope")


def validate(snapshot):
    """Only a versioned schema projection is accepted. No free-form notes or values."""
    require(
        isinstance(snapshot, dict)
        and set(snapshot)
        == {
            "schema",
            "provider",
            "origin",
            "contract",
            "source",
            "snapshot",
            "objects",
        }
        and snapshot["schema"] == "akg.catalog-projection/1"
        and (snapshot["provider"], snapshot["origin"])
        in {("epri-catalog", "sqlite_snapshot"), ("fixture", "synthetic")}
        and all(HEX.fullmatch(snapshot[k]) for k in ("contract", "source", "snapshot"))
        and isinstance(snapshot["objects"], list)
        and 0 < len(snapshot["objects"]) <= 32
    )
    objects, keys = set(), set()
    for obj in snapshot["objects"]:
        require(
            isinstance(obj, dict)
            and set(obj) == {"id", "label", "ref", "columns"}
            and OBJECT.fullmatch(obj["id"])
            and obj["id"] not in objects
            and LABEL.fullmatch(obj["label"])
            and obj["label"].strip()
            and HEX.fullmatch(obj["ref"])
            and obj["ref"] not in keys
            and isinstance(obj["columns"], list)
            and 0 < len(obj["columns"]) <= 512
        )
        objects.add(obj["id"])
        keys.add(obj["ref"])
        for col in obj["columns"]:
            require(
                isinstance(col, dict)
                and set(col) == {"label", "type", "ref", "primary", "reference"}
                and (
                    col["label"] is None
                    or (LABEL.fullmatch(col["label"]) and col["label"].strip())
                )
                and HEX.fullmatch(col["ref"])
                and col["ref"] not in keys
                and type(col["primary"]) is bool
                and col["type"] in TYPES
                and col["reference"] in REFERENCES
            )
            keys.add(col["ref"])


def normalized(label):
    return unicodedata.normalize("NFKC", label).strip().casefold()


def candidates(term, label, objects):
    """A shared suffix only qualifies for inspection. Never choose among alternatives."""
    name = normalized(label)
    for obj in objects:
        actual = normalized(obj["label"])
        if actual == name:
            yield obj, "name"
        elif len(name) >= 2 and actual.endswith(name):
            yield obj, "qualifier"
        elif term == obj["id"]:
            yield obj, "id_only"


def column_candidates(obj, label, field):
    name = normalized(field)
    qualifiers = {normalized(obj["label"]), normalized(label)}
    for col in obj["columns"]:
        if not col["label"]:
            continue
        title = normalized(col["label"])
        names = {title}
        names.update(
            title[len(prefix) :] for prefix in qualifiers if title.startswith(prefix)
        )
        if name in names:
            yield col
        elif name in {"标识", "id"} and col["primary"] and names & {"标识", "id"}:
            yield col


def check_field(obj, label, read):
    matches = list(column_candidates(obj, label, read["field"]))
    evidence = {k: read[k] for k in ("field", "code", "unit", "role") if k in read}
    if not matches:
        status = (
            "incomplete" if any(not c["label"] for c in obj["columns"]) else "absent"
        )
    elif len(matches) > 1:
        status = "ambiguous"
    elif matches[0]["reference"] == "code":
        status = "code"
    elif matches[0]["reference"] != "none":
        status = "reference"
    elif "unit" in read:
        status = (
            "unit_unknown"
            if matches[0]["type"] in {"integer", "decimal"}
            else "type_unknown"
        )
    elif read.get("kind") == "text" and matches[0]["type"] != "text":
        status = "type_unknown"
    else:
        status = "candidate"
    return dict(**evidence, status=status, matches=matches)


def compare(snapshot, links):
    """No names from the LLM or unobserved fields from a whole object participate."""
    groups = []
    for link in links:
        used = {}
        for read in [*link["attributes"], *link["metrics"]]:
            used.setdefault((read["code"], read.get("role")), read)
        if not used:
            continue
        alternatives = []
        for obj, basis in candidates(link["term"], link["label"], snapshot["objects"]):
            fields = (
                []
                if basis == "id_only"
                else [check_field(obj, link["label"], read) for read in used.values()]
            )
            alternatives.append(
                dict(
                    id=obj["id"],
                    label=obj["label"],
                    ref=obj["ref"],
                    basis=basis,
                    fields=fields,
                )
            )
        status = "missing"
        if len(alternatives) > 1:
            status = "ambiguous"
        elif alternatives:
            status = (
                "name_conflict"
                if alternatives[0]["basis"] == "id_only"
                else "candidate"
            )
        groups.append(
            dict(
                term=link["term"],
                label=link["label"],
                sites=link["sites"],
                status=status,
                alternatives=alternatives,
                used=sorted({r["code"] for r in used.values()}),
            )
        )
    if groups:
        return dict(
            origin=snapshot["origin"],
            provider=snapshot["provider"],
            source=snapshot["source"],
            snapshot=snapshot["snapshot"],
            contract=snapshot["contract"],
            projection=digest(snapshot),
            objects=len(snapshot["objects"]),
            groups=groups,
            executable=False,
        )


def scope(draft, report, inference):
    check = inference.get("metric_check")
    if (
        check
        and check["report"] == report
        and check["catalog"] == inference.get("catalog")
    ):
        return digest(
            [
                draft,
                report,
                inference["audit"],
                inference["catalog"],
                inference.get("source_hints"),
                check["revision"],
            ]
        )


def bindings(db, draft=None):
    """Only the newest attachment can be active. A damaged revision cannot revive an old one."""
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='catalog_reviews'"
    ).fetchone():
        return {}
    result, snapshots = {}, {}
    sql = """SELECT r.draft,r.scope,r.projection,r.revision,p.payload
        FROM catalog_reviews r LEFT JOIN catalog_projections p ON p.revision=r.projection
        WHERE r.seq=(SELECT MAX(h.seq) FROM catalog_reviews h WHERE h.draft=r.draft)"""
    for key, bound, ref, rev, raw in db.execute(
        sql + (" AND r.draft=?" if draft else ""), (draft,) if draft else ()
    ):
        if rev != digest([key, bound, ref]):
            continue
        if ref not in snapshots:
            try:
                item = json.loads(raw)
                validate(item)
                require(digest(item) == ref)
            except (ValueError, KeyError, TypeError, RecursionError):
                item = None
            snapshots[ref] = item
        if snapshots[ref]:
            result[key] = (bound, snapshots[ref])
    return result
