"""Validate synthetic row contracts against JVM evidence and an independent dictionary."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

from workbench.reader_usage import artifact, source_chain
from .contextual import digest, project_catalog, hits

QUANTITIES = {
    "kV": "voltage",
    "MW": "active_power",
    "kW": "active_power",
    "MVA": "apparent_power",
    "MWh": "energy",
    "kWh": "energy",
    "1": "coefficient",
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def resolve_row(report, method, source, rows):
    path = source["path"]
    chain = source_chain(report, method, source)
    first, last = chain[0], chain[-1]
    keys = []
    for j, site in zip(path, chain, strict=True):
        args = [
            (i, v)
            for i, k, v in report["facts"].get(site["caller"], [])
            if k == "string_argument"
        ]
        if "argument_paths" in report:
            keys.extend(v for i, v in args if i in report["argument_paths"][j])
        else:
            keys.extend(
                v
                for i, v in args
                if i == site["offset"]
                or (site is last and i < site["offset"] and len(args) == 1)
            )
    require(len(keys) == 1, "missing or ambiguous allowed data key")
    matches = [
        s
        for s in rows
        if s["key"] == keys[0]
        and s["anchor"] == last["callee"]
        and s["reader"] == first["callee"]
    ]
    require(len(matches) == 1, "missing or ambiguous row contract")
    row = matches[0]
    require(
        row["reader_sha256"] == artifact(report, first["callee"])
        and row["adapter_sha256"] == artifact(report, last["caller"]),
        "reader or adapter version mismatch",
    )
    return row


def resolve(report, binding, side, rows, metrics, catalog):
    source = binding[side]
    path = source["path"]
    row = resolve_row(report, binding["method"], source, rows)
    columns = row["columns"]
    j, k = source["column"], source.get("key")
    require(type(j) is int and 0 <= j < len(columns), "invalid column index")
    require(len({c["name"] for c in columns}) == len(columns), "ambiguous column name")
    identity = None
    if side == "scalar":
        require(row.get("encoding") == source["encoding"], "scalar encoding mismatch")
        if source["encoding"] == "scalar":
            require(j == 0 and len(columns) == 1, "ambiguous scalar")
    else:
        require(row.get("encoding", "rows") == "rows", "expected rows")
        require(
            type(k) is int and 0 <= k < len(columns) and j != k, "invalid row indices"
        )
        identity = columns[k].get("identity")
        require(isinstance(identity, str) and identity, "missing join identity")
    options = [m for m in metrics if m["key"] == row["key"] and m["column"] == j]
    require(len(options) == 1, "missing or ambiguous metric")
    m = options[0]
    require(
        type(m["column"]) is int and m["name"] == columns[j]["name"],
        "column order mismatch",
    )
    require(
        m["object"] == row["object"]
        and m["field"] in catalog.get(row["object"], {}).get("fields", []),
        "catalog mismatch",
    )
    require(
        m["unit"] == columns[j].get("unit")
        and QUANTITIES.get(m["unit"]) == m["quantity"]
        and m["quantity"],
        "unit or quantity mismatch",
    )
    return dict(
        code=m["code"],
        field=m["field"],
        term=m["object"],
        quantity=m["quantity"],
        unit=m["unit"],
        column=j,
        key=k,
        identity=identity,
        path=path,
        operand=side,
    )


class UnknownType(Exception):
    """No rule for this expression. Never propagate a partial result."""


def value_type(metric):
    return dict(quantity=metric["quantity"], unit=metric["unit"])


def numeric_returns(report, rows, dictionary, catalog, pairs):
    """Propagate verified dimensions in dependency order. Never equate kW with MW."""
    from .contextual import batches, paths

    typed = {p["method"]: p["output"] for p in pairs if "output" in p}
    checks = []
    for batch in batches(paths(report)):
        for i in batch:
            unit = report["units"][i]
            method = unit["entry"]
            root = report.get("returns", {}).get(method, {}).get("root")
            if not root or not method.endswith(")I") or method in typed:
                continue
            reads = []
            references = []

            def read(call, index, encoding, offset):
                if call["op"] not in ("call", "static_call") or "path" not in call:
                    raise UnknownType
                path = call["path"]
                require(
                    path
                    and call["site"] == path[0]
                    and set(path) <= set(unit["site_ids"]),
                    "unbound scalar call",
                )
                require(
                    report["calls"][path[0]]["callee"] == call["callee"],
                    "scalar target mismatch",
                )
                source = dict(
                    source=call["offset"], path=path, column=index, encoding=encoding
                )
                metric = resolve(
                    report,
                    dict(method=method, scalar=source),
                    "scalar",
                    rows["sources"],
                    dictionary["metrics"],
                    catalog,
                )
                reads.append(dict(metric, offset=offset))
                return value_type(metric)

            def visit(term, parsing=False):
                op = term["op"]
                children = term.get("children", [])
                if op == "return_value":
                    return visit(children[0])
                if op == "parse_int":
                    return visit(children[0], True)
                if op in ("abs", "negate") and not parsing:
                    return visit(children[0])
                if op == "choose" or (op in ("add", "subtract") and not parsing):
                    left, right = (visit(c, parsing) for c in children[-2:])
                    require(left == right, "incompatible branch or arithmetic units")
                    return left
                if op in ("call", "static_call"):
                    if parsing:
                        return read(term, 0, "scalar", term["offset"])
                    target = term["callee"]
                    if "unit" not in term or target not in typed:
                        raise UnknownType
                    site = term["site"]
                    require(
                        site in unit["site_ids"]
                        and report["units"][term["unit"]]["entry"] == target
                        and all(
                            report["calls"][site][k] == v
                            for k, v in (
                                ("caller", method),
                                ("offset", term["offset"]),
                                ("callee", target),
                            )
                        ),
                        "wrong numeric dependency",
                    )
                    references.append(
                        dict(candidate=term["unit"], site=site, **typed[target])
                    )
                    return typed[target]
                if op == "array_index" and parsing:
                    split, index = children
                    if split["op"] != "split" or index["op"] != "literal":
                        raise UnknownType
                    args = split["children"]
                    require(
                        len(args) == 3
                        and args[1]["op"] == "comma"
                        and args[2]["op"] == "literal"
                        and args[2]["value"] == -1,
                        "unverified delimiter or trailing columns",
                    )
                    return read(
                        args[0], index["value"], "comma_keep_empty", term["offset"]
                    )
                raise UnknownType

            try:
                output = visit(root)
            except UnknownType:
                continue
            typed[method] = output
            checks.append(
                dict(
                    method=method,
                    offset=root["offset"],
                    reads=reads,
                    dependencies=references,
                    output=output,
                )
            )
    return checks


def verify(report, raw, inputs):
    rows, dictionary = inputs["rows"], inputs["dictionary"]
    from . import states

    decisions = rows["schema"] == "akg.synthetic-rows/5"
    functions = decisions or rows["schema"] == "akg.synthetic-rows/4"
    if decisions:
        states.verify_report(report)
        require(
            report.get("states", {}).get("book")
            == states.book(dictionary["state_codes"]),
            "unverified state code list",
        )
    collections = functions or rows["schema"] == "akg.synthetic-rows/3"
    extended = collections or rows["schema"] == "akg.synthetic-rows/2"
    if extended:
        require(
            dictionary["schema"]
            == rows["schema"].replace("synthetic-rows", "synthetic-metrics")
            and rows.get("synthetic") is True
            and dictionary.get("synthetic") is True
            and rows["scope"] == dictionary["scope"]
            and bool(rows["scope"]),
            "expected synthetic value contracts",
        )
    else:
        require(
            rows["schema"] == "akg.synthetic-rows/1"
            and dictionary["schema"] == "akg.synthetic-metrics/1"
            and rows["scope"] == dictionary["scope"] == "GOAS synthetic fixture only",
            "expected synthetic contracts",
        )
    catalog = project_catalog(raw)
    codes = [m["code"] for m in dictionary["metrics"]]
    if collections:
        codes.extend(m["code"] for m in dictionary["attributes"])
    require(
        len(set(codes)) == len(codes)
        and all(re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", c) for c in codes),
        "invalid or duplicate metric code",
    )
    pairs = []
    seen = set()
    for b in report.get("operand_sources", []):
        key = b["method"], b["offset"]
        fold = b.get("kind") == "integer_reduction"
        if fold and not extended:
            continue
        require(key not in seen, "duplicate operand sources")
        if fold:
            root = report.get("returns", {}).get(key[0], {}).get("root")
            require(
                root
                and root["offset"] == key[1]
                and root["op"] == "return_value"
                and b["operator"] in ("add", "subtract")
                and root["children"][0]["op"] == "fold_" + b["operator"],
                "unbound reduction",
            )
        else:
            require(
                any(
                    i == b["offset"] and k == "scaled_skip"
                    for i, k, _ in report["facts"][b["method"]]
                ),
                "unbound comparison",
            )
        seen.add(key)
        x, y = [
            resolve(report, b, side, rows["sources"], dictionary["metrics"], catalog)
            for side in ("x", "y")
        ]
        require(x["identity"] == y["identity"], "incompatible join identities")
        pair = dict(method=key[0], offset=key[1], x=x, y=y)
        if fold:
            require(
                x["quantity"] == "coefficient" and x["unit"] == "1",
                "unverified multiplier",
            )
            pair.update(kind="integer_reduction", output=value_type(y))
        else:
            require(value_type(x) == value_type(y), "incompatible operands")
        pairs.append(pair)
    values = (
        numeric_returns(report, rows, dictionary, catalog, pairs) if extended else []
    )
    groups = []
    if collections:
        from .set_fields import verify_sets

        groups = verify_sets(report, rows, dictionary, catalog)
    programs = []
    if functions:
        from .pipeline_fields import verify_functions

        programs = verify_functions(report, rows, dictionary, catalog)
    require(
        pairs or values or groups or programs,
        "no supported comparisons or numeric expressions",
    )
    return dict(
        schema="akg.synthetic-check/1",
        report=digest(report),
        catalog=digest(raw),
        rows=digest(rows),
        dictionary=digest(dictionary),
        pairs=pairs,
        **({"values": values} if extended else {}),
        **({"collections": groups} if collections else {}),
        **({"pipelines": programs} if functions else {}),
        **({"state_codes": dictionary["state_codes"]} if decisions else {}),
        executable=False,
    )


def attach(report, raw, inputs, data):
    if inputs is None:
        return
    result = verify(report, raw, inputs)
    catalog = project_catalog(raw)
    for candidate in data["candidates"]:
        matches = hits(data, candidate, catalog)
        for pair in result["pairs"]:
            method = data["sites"][pair["x"]["path"][0]]["caller"]
            if method not in candidate.get("evidence_methods", []):
                continue
            if all(
                set(s["path"]) <= set(candidate["site_ids"])
                and set(s["path"]).intersection(matches.get(s["term"], []))
                for s in (pair["x"], pair["y"])
            ):
                candidate.setdefault("synthetic_metric_pairs", []).append(
                    dict(pair, method=method, check=digest(result))
                )
        for kind in ("collections", "pipelines"):
            for group in result.get(kind, []):
                reads = group["reads"]
                method = data["sites"][reads[0]["path"][0]]["caller"]
                if candidate["entry"] == method and all(
                    set(a["path"]) <= set(candidate["site_ids"])
                    and set(a["path"]).intersection(matches.get(a["term"], []))
                    for a in reads
                ):
                    candidate.setdefault("synthetic_" + kind, []).append(
                        dict(group, method=method, check=digest(result))
                    )
        for item in result.get("values", []):
            reads = item["reads"]
            if not reads:
                continue
            method = data["sites"][reads[0]["path"][0]]["caller"]
            if method not in candidate.get("evidence_methods", []):
                continue
            if all(
                set(s["path"]) <= set(candidate["site_ids"])
                and set(s["path"]).intersection(matches.get(s["term"], []))
                for s in reads
            ):
                candidate.setdefault("synthetic_value_checks", []).append(
                    dict(item, method=method, check=digest(result))
                )


def install(directory, result):
    path = directory / "drafts.sqlite3"
    with (
        closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)) as db,
        db,
    ):
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT report FROM discovery_evidence WHERE revision=?",
            (result["report"],),
        ).fetchone()
        require(
            row and digest(json.loads(row[0])) == result["report"], "unknown report"
        )
        notes = db.execute(
            "SELECT note FROM discovery_imports WHERE revision=?", (result["report"],)
        )
        require(
            any(
                (json.loads(note) or {}).get("inference", {}).get("catalog")
                == result["catalog"]
                for (note,) in notes
            ),
            "unknown catalog revision",
        )
        db.execute("""CREATE TABLE IF NOT EXISTS metric_checks (
          report TEXT, catalog TEXT, revision TEXT, payload TEXT, PRIMARY KEY(report,catalog))""")
        key = result["report"], result["catalog"]
        existing = db.execute(
            "SELECT revision FROM metric_checks WHERE report=? AND catalog=?", key
        ).fetchone()
        require(
            not existing or existing[0] == digest(result),
            "different metric evidence already installed",
        )
        db.execute(
            "INSERT OR IGNORE INTO metric_checks VALUES (?,?,?,?)",
            (*key, digest(result), json.dumps(result)),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "catalog", "rows", "dictionary"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--draft-dir", type=Path)
    args = parser.parse_args()
    try:
        result = verify(
            json.loads(args.report.read_text()),
            json.loads(args.catalog.read_text()),
            dict(
                rows=json.loads(args.rows.read_text()),
                dictionary=json.loads(args.dictionary.read_text()),
            ),
        )
        if args.draft_dir:
            install(args.draft_dir, result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
