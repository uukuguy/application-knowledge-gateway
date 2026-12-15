"""Compare anonymous positions to a bounded catalog projection. Never serialize sample cells."""

from collections import Counter
from dataclasses import dataclass
from itertools import permutations
import re

from akg.knowledge import digest
from workbench.catalog_review import validate
from .metrics import require


@dataclass(frozen=True, repr=False)
class Reference:
    object_ref: str
    fields: tuple[
        tuple[str, str], ...
    ]  # (column ref, representation) in projection order
    rows: tuple[tuple[str, ...], ...]


@dataclass(frozen=True, repr=False)
class Window:
    report: str
    reader: str
    projection: str
    observed: tuple[tuple[str, ...], ...]
    references: tuple[Reference, ...]


def width(rows):
    require(type(rows) is tuple and 1 <= len(rows) <= 32, "outside row budget")
    count = len(rows[0])
    require(
        1 <= count <= 6
        and all(
            type(row) is tuple
            and len(row) == count
            and all(type(v) is str and v.strip() and len(v) <= 256 for v in row)
            for row in rows
        ),
        "missing or inconsistent sample positions",
    )
    return count


def fits(value, kind):
    """Conservative decimal subset of the supported JVM parse operations."""
    limit = {"int32": 2**31, "int64": 2**63}[kind]
    return bool(re.fullmatch(r"[+-]?[0-9]+", value)) and -limit <= int(value) < limit


def index(window, objects, decoded):
    require(1 <= len(window.references) <= 8, "outside reference budget")
    refs = {}
    for ref in window.references:
        key = ref.object_ref
        require(key in objects and key not in refs, "unknown or duplicate object")
        cols = {col["ref"]: col for col in objects[key]["columns"]}
        require(
            width(ref.rows) == len(ref.fields) == len(set(ref.fields)),
            "invalid or duplicate representation",
        )
        primary = []
        for i, (field, form) in enumerate(ref.fields):
            require(
                field in cols
                and (
                    form == "raw"
                    or (
                        form == "dictionary_integer"
                        and cols[field]["reference"] == "code"
                        and not cols[field]["primary"]
                        and (field, "raw") in ref.fields
                    )
                ),
                "unverified reference representation",
            )
            if form == "dictionary_integer":
                raw = ref.fields.index((field, "raw"))
                for row in ref.rows:
                    require(
                        fits(row[i], "int64")
                        and decoded.setdefault((field, row[raw]), row[i]) == row[i],
                        "inconsistent dictionary view",
                    )
            if cols[field]["primary"]:
                primary.append(i)
        require(len(primary) == 1, "need a single projected primary key")
        (pk,) = primary
        keys = {}
        for row in ref.rows:
            require(row == keys.setdefault(row[pk], row), "conflicting duplicate keys")
        refs[key] = (ref, pk, set(keys))
    return refs


def bag(rows, positions):
    """A multiset of tuples preserves duplicates and within-row associations."""
    return Counter(tuple(row[i] for i in positions) for row in rows)


def alternatives(rows, positions, refs):
    observed = bag(rows, positions)
    distributions = [bag(rows, [p]) for p in positions]
    for key, (ref, pk, _) in sorted(refs.items()):
        if len(rows) != len(ref.rows) or len(positions) > len(ref.fields):
            continue
        projected = [bag(ref.rows, [i]) for i in range(len(ref.fields))]
        # At most 6! assignments per object. Two views of a code are one physical field.
        for order in permutations(range(len(ref.fields)), len(positions)):
            if pk not in order or len({ref.fields[i][0] for i in order}) != len(order):
                continue
            if [projected[i] for i in order] != distributions:
                continue
            yield key, order, observed == bag(ref.rows, order)


def align(profile, snapshot, fit, holdout):
    """Freeze candidates on the first window. The second window can only refute one."""
    validate(snapshot)
    revision = digest(snapshot)
    objects = {obj["ref"]: obj for obj in snapshot["objects"]}
    readers = [r for r in profile["readers"] if r["ref"] == fit.reader]
    require(
        profile["schema"] == "akg.reader-usage/1"
        and len(readers) == 1
        and readers[0]["encoding"] == "rows"
        and profile["report"] == fit.report == holdout.report
        and fit.reader == holdout.reader
        and revision == fit.projection == holdout.projection,
        "different source or reader revisions",
    )
    size = width(fit.observed)
    require(width(holdout.observed) == size, "reader width changed")
    decoded = {}
    train, test = (index(w, objects, decoded) for w in (fit, holdout))
    require(train.keys() == test.keys(), "different reference scope")
    for key, (ref, _, keys) in train.items():
        other, _, reserved = test[key]
        require(ref.fields == other.fields, "different field projections")
        require(keys.isdisjoint(reserved), "overlapping reference keys")

    positions, gaps, incompatible = [], [], set()
    for item in readers[0]["columns"]:
        p = item["position"]
        if p >= size:
            gaps.append(dict(position=p, reason="not_observed"))
        elif len(bag(fit.observed, [p])) < 2:
            gaps.append(dict(position=p, reason="no_variation"))
        else:
            positions.append(p)
            for use in item["uses"]:
                kind = use["parse"]
                if kind != "untyped" and any(
                    not fits(row[p], kind)
                    for window in (fit, holdout)
                    for row in window.observed
                ):
                    incompatible.add((p, use["entry"], kind))
    result = dict(
        schema="akg.position-alignment/1",
        scope="synthetic"
        if snapshot["origin"] == "synthetic"
        else "same_source_control",
        report=profile["report"],
        reader=fit.reader,
        projection=revision,
        observed_rows=[len(fit.observed), len(holdout.observed)],
        positions=positions,
        gaps=gaps,
        incompatible_uses=[
            dict(position=p, entry=e, parse=k) for p, e, k in sorted(incompatible)
        ],
        marginal_matches=0,
        joint_matches=0,
        status="insufficient_variation",
        bindings=[],
        selectors=[],
        semantics_verified=False,
        independent_reference_verified=False,
        executable=False,
        published=False,
    )
    if len(positions) < 2:
        return result
    found = []
    for key, order, exact in alternatives(fit.observed, positions, train):
        result["marginal_matches"] += 1
        if exact:
            found.append((key, order))
    result["joint_matches"] = len(found)
    if len(found) != 1:
        result["status"] = "ambiguous" if found else "no_joint_match"
        return result
    ((key, order),) = found
    if bag(holdout.observed, positions) != bag(test[key][0].rows, order):
        result["status"] = "holdout_disagrees"
        return result
    if any(len(bag(holdout.observed, [p])) < 2 for p in positions):
        result["status"] = "holdout_no_variation"
        return result
    result["status"] = (
        "sample_candidate" if result["scope"] == "synthetic" else "control_match"
    )
    obj = objects[key]
    cols = {col["ref"]: col for col in obj["columns"]}
    for position, j in zip(positions, order, strict=True):
        field, form = train[key][0].fields[j]
        result["bindings"].append(
            dict(
                position=position,
                object=obj["id"],
                object_ref=key,
                column=field,
                label=cols[field]["label"],
                primary=cols[field]["primary"],
                form=form,
            )
        )
    result["selectors"] = [
        item
        for item in profile["selector_shapes"]
        if item["reader"] == fit.reader
        and {item["condition"], item["projection"]} <= set(positions)
        and not any(entry == item["entry"] for _, entry, _ in incompatible)
    ]
    return result
