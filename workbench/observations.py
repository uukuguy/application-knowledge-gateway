"""Read local experiment receipts. No provider, JVM, model invocation or execution grant."""

import json
import math
import re
import struct

from akg.knowledge import digest
from .operator_review import review
from . import (
    argument_evidence,
    decision_cases,
    selector_template,
    scalar_predicate,
    predicate_use,
    selector_boundary,
    step_checks,
    thresholds,
)

SCHEMA = "akg.runtime-observation/1"
SOURCES = ("synthetic", "sqlite_snapshot")
# Reconstruct the revision using the original file set for older receipts.
PREVIEW_SCHEMAS = {
    frozenset({"__main__.py", "selection.py"}): "akg.operator-preview/2",
    frozenset(
        {"__main__.py", "selection.py", "selector_template.py"}
    ): "akg.operator-preview/3",
    frozenset(selector_template.FILES): selector_template.SCHEMA,
}
HEX = re.compile(r"[a-f0-9]{64}")
KEY = re.compile(r"[a-z][a-z_0-9]{0,39}")


def latest(db, draft=None):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='runtime_observations'"
    ).fetchone():
        return {}
    sql = "SELECT draft,report,source,revision,payload FROM runtime_observations"
    if draft:
        sql += " WHERE draft=?"
    result = {}
    seen = set()
    prior_comparison = set()
    for key, ref, kind, revision, text in db.execute(
        sql + " ORDER BY rowid DESC", (draft,) if draft else ()
    ):
        prior = (key, kind) in seen
        if kind not in SOURCES or (prior and key not in prior_comparison):
            continue
        if prior and kind != "sqlite_snapshot":
            continue
        # A corrupt current record must not silently reveal a superseded conclusion.
        seen.add((key, kind))
        try:
            item = json.loads(text)
            paired = "paired_contract" in item["source"]
            if prior and not paired:
                continue
            if prior:
                prior_comparison.discard(key)
            if (
                item["draft"] == key
                and item["report"] == ref
                and item["source"]["kind"] == kind
                and digest(item) == revision
            ):
                if prior:
                    # Keep the earlier paired run separate, never as current evidence.
                    result[key].append({"previous_pair": item})
                else:
                    result.setdefault(key, []).append(item)
                    if kind == "sqlite_snapshot" and not paired:
                        prior_comparison.add(key)
        except (TypeError, ValueError, KeyError):
            continue
    return result


def count(x):
    return type(x) is int and 0 <= x <= 50000


def ordered_reuse(op, reuse):
    if reuse["schema"] == "akg.synthetic-reuse/1":
        return "loops" not in reuse
    if reuse["schema"] != "akg.synthetic-reuse/2":
        return False
    loops = reuse["loops"]
    client = loops["mcp"]
    cases = loops["cases"]
    candidates = loops["candidates"]
    return (
        loops["schema"] == "akg.ordered-reuse/1"
        and loops["executable"] is loops["published"] is False
        and HEX.fullmatch(loops["report"])
        and HEX.fullmatch(loops["package"])
        and loops["report"] not in (reuse["primary"], reuse["second"])
        and loops["operator"] == op["operator"]
        and count(cases)
        and cases > 0
        and isinstance(candidates, list)
        and len(candidates) > 0
        and candidates == sorted(set(candidates))
        and all(HEX.fullmatch(ref) for ref in candidates)
        and count(loops["typed"])
        and loops["typed"] == len(candidates) + 3
        and set(loops["differences"])
        == {"comparison", "quantity", "projection", "distinct", "break", "sort"}
        and all(count(v) and 0 < v <= cases for v in loops["differences"].values())
        and all(client[k] == op[k] for k in ("name", "revision", "archive"))
        and client["authorized"] is False
        and client["confirmed"] == cases + 2
        and client["rejected"] == 7
    )


def reused(op, report):
    item = op["reuse"]
    client = item["mcp"]
    cases = item["cases"]
    return (
        ordered_reuse(op, item)
        and item["primary"] == report
        and HEX.fullmatch(item["second"])
        and item["second"] != report
        and item["operator"] == op["operator"]
        and item["published"] is False
        and item["executable"] is False
        and count(cases)
        and cases > 0
        and all(
            count(item[k]) and item[k] > 0 for k in ("selected", "sources", "groups")
        )
        and item["selected"] + 1 == item["sources"]
        and set(item["differences"])
        == {"comparison", "quantity", "projection", "distinct"}
        and all(count(v) and 0 < v <= cases for v in item["differences"].values())
        and all(client[k] == op[k] for k in ("name", "revision", "archive"))
        and client["authorized"] is False
        and client["confirmed"] == cases + 2
        and client["rejected"] == 7
    )


def sampled_callers(item, op):
    """Bind a masked cross-caller comparison to this exact historical sample."""
    sample = op["sample_reuse"]
    trial = op["reuse"]
    cases = item["cases"]
    source = item["source"]
    expected = [t["result_rows"] for t in cases]
    return (
        source.get("kind") == "sqlite_snapshot"
        and source["object"] == "line"
        and trial["schema"] == "akg.synthetic-reuse/2"
        and 2 <= len(cases) <= 5
        and set(sample)
        == {
            "schema",
            "source",
            "cases",
            "reports",
            "candidate",
            "operator",
            "revision",
            "entries",
            "counts",
            "ordered",
            "production_verified",
            "executable",
        }
        and sample["schema"] == "akg.masked-reuse/1"
        and sample["source"] == digest(source)
        and sample["cases"] == digest(cases)
        and sample["reports"]
        == [item["report"], trial["second"], trial["loops"]["report"]]
        and all(sample[k] == op[k] for k in ("candidate", "operator", "revision"))
        and all(count(n) for n in sample["entries"])
        and sample["entries"]
        == [1, trial["selected"], len(trial["loops"]["candidates"])]
        and sample["counts"] == expected
        and all(count(n) for n in sample["counts"])
        and all(count(n) and 0 < n <= source["accepted"] for n in expected[:-1])
        and count(expected[-1])
        and expected[-1] == 0
        and [t["case"] for t in cases]
        == [*(f"hit_{i}" for i in range(1, len(cases))), "absent"]
        and all(
            t["operator_matches"] is True
            and t["status"] == "match"
            and t["outcome"] == "returned"
            and t["path_matches"] is True
            and len(t["reads"]) == 1
            and t["reads"][0]["rows"] == source["accepted"]
            for t in cases
        )
        and op["confirmed"] == len(cases) + 2
        and op["rejected"] == 7
        and sample["ordered"] is True
        and sample["production_verified"] is sample["executable"] is False
    )


def backend_checked(source, op):
    """Bind the pure function check to the same projection and MCP implementation."""
    proof = op["backend_check"]
    counts = proof.get("matched_rows")
    module = op["code"].get(selector_template.MODULE)
    return (
        source["kind"] == "sqlite_snapshot"
        and source["object"] == "line"
        and source["environment"] == "historical_copy"
        and source["access"] == "in_process"
        and "sample_reuse" in op
        and module is not None
        and HEX.fullmatch(module)
        and isinstance(counts, list)
        and 2 <= len(counts) <= 33
        and all(count(n) for n in counts)
        and all(n > 0 for n in counts[:-1])
        and counts[-1] == 0
        and sum(counts) == source["accepted"]
        # The JVM trial is limited to four observed values plus an absent one.
        and counts[:-1][:4] + [0] == op["sample_reuse"]["counts"]
        and digest(proof)
        == digest(selector_boundary.backend_summary(source, module, counts))
    )


def historical_source(origin):
    packages = {"epri-catalog-mcp", "epri-query-mcp"}
    receipts = origin["receipts"]
    expected = {
        "line": [["ID", "VOLTAGE_TYPE"], ["CODE", "NAME"]],
        "common_station": [["ID", "NAME"]],
    }
    paired = {"paired_contract", "paired_instance", "paired_references"}
    if paired.intersection(origin) and not (
        paired <= origin.keys()
        and HEX.fullmatch(origin["paired_contract"])
        and HEX.fullmatch(origin["paired_instance"])
        and len(origin["paired_references"]) == len(receipts)
        and all(
            HEX.fullmatch(ref)
            and (
                origin["paired_instance"] != origin["query_instance"]
                or ref == row["reference"]
            )
            for ref, row in zip(origin["paired_references"], receipts, strict=True)
        )
    ):
        return False
    return (
        origin["provider"] == "epri-query"
        and origin["access"] == "in_process"
        and origin["environment"] == "historical_copy"
        and all(
            HEX.fullmatch(origin[k])
            for k in ("snapshot", "contract", "identity", "query_instance")
        )
        and all(
            set(origin[k]) == packages
            and all(HEX.fullmatch(v) for v in origin[k].values())
            for k in ("backends", "wheels")
        )
        and origin["transaction_verified"] is False
        and origin["historical_validity_verified"] is False
        and [r["fields"] for r in receipts] == expected.get(origin["object"])
        and all(
            HEX.fullmatch(r["reference"])
            and count(r["rows"])
            and count(r["limit"])
            and r["rows"] <= r["limit"] <= 33
            and type(r["truncated"]) is bool
            for r in receipts
        )
        and (len(receipts) == 1 or receipts[1]["truncated"] is False)
        and count(origin["accepted"])
        and 0 < origin["accepted"] <= receipts[0]["rows"] <= receipts[0]["limit"] <= 32
        and set(origin["skipped"]) == {"unrepresentable", "unresolved_voltage"}
        and all(count(v) for v in origin["skipped"].values())
        and sum(origin["skipped"].values()) + origin["accepted"] == receipts[0]["rows"]
    )


def consistent(item, report, unit, ir, check):
    if (
        bool(
            {
                "projection_examples",
                "backend_check_sha256",
                "argument_contrasts",
                "grouped_results",
                "threshold_examples",
                "predicate_examples",
                "decision_examples",
                "previous_pair",
                "prior_comparison",
            }
            & item.keys()
        )
        or item["schema"] != SCHEMA
        or item["executable"] is not False
        or item["production_verified"] is not False
        or item["application"] != "synthetic_goas"
        or item["entry"] != unit["entry"]
        or item["report"] != ir["report"]
        or item["observed"] != ir["observed"]
        or item["package"] != report["package_sha256"]
        or item["check"] != check["revision"]
        or not HEX.fullmatch(item["observer"])
        or item["draft"]
        != digest([item["namespace"], unit["entry"], ir["report"]])[:32]
    ):
        return False
    origin = item["source"]
    if origin["kind"] not in SOURCES:
        return False
    local = origin["kind"] == "sqlite_snapshot"
    if local:
        if not historical_source(origin):
            return False
    elif origin != {"kind": "synthetic"}:
        return False
    if "decision_experiment" in item and not decision_cases.receipt(
        item, report, unit, check
    ):
        return False
    if "threshold_experiment" in item and not thresholds.receipt(
        item, report, unit, check
    ):
        return False
    if "predicate_experiment" in item and (
        "threshold_experiment" not in item
        or "operator" in item
        or not scalar_predicate.receipt(item, report, unit, check)
    ):
        return False
    if "predicate_use_experiment" in item and (
        "predicate_experiment" not in item
        or not predicate_use.receipt(item, report, unit, check)
    ):
        return False
    if "operator" in item:
        op = item["operator"]
        selection = review(report, unit, check)
        schema = PREVIEW_SCHEMAS.get(frozenset(op["code"]))
        if not (
            selection["reason"] == "eligible"
            and op["authorized"] is False
            and op["name"] == selector_template.NAME
            and selector_template.matches(selection)
            and op["operator"] == selection["operator"]
            and op["candidate"] == selection["candidate"]
            and HEX.fullmatch(op["archive"])
            and reused(op, item["report"])
            and ("sample_reuse" not in op or sampled_callers(item, op))
            and ("backend_check" not in op or backend_checked(item["source"], op))
            and ("boundary" not in op or selector_boundary.accepted(item, op))
            and schema is not None
            and all(HEX.fullmatch(k) for k in op["code"].values())
            and op["validation"]["counterexample_detected"] is True
            and count(op["validation"]["cases"])
            and op["validation"]["cases"] > 0
            and HEX.fullmatch(op["validation"]["witness"])
            and op["revision"]
            == digest(
                dict(
                    schema=schema,
                    roles=selection["roles"],
                    definition=selection["definition"],
                    operator=op["operator"],
                    candidate=op["candidate"],
                    report=item["report"],
                    instrumentation=item["observer"],
                    code=op["code"],
                    validation=op["validation"],
                    authorized=False,
                )
            )
        ):
            return False
    if not 1 <= len(item["cases"]) <= 32 or len(
        {c["case"] for c in item["cases"]}
    ) != len(item["cases"]):
        return False
    try:
        argument_evidence.checked(item, report, unit)
    except (TypeError, KeyError, ValueError, IndexError, AttributeError):
        return False
    allowed = step_checks.sites(report, unit)
    compared_rows = any("projection_matches" in c for c in item["cases"])
    for c in item["cases"]:
        if not (
            KEY.fullmatch(c["case"])
            and c["outcome"] in {"returned", "index", "guard", "number", "null"}
            and ("synthetic_result" in c) != local
            and c["reads"]
            and len(c["reads"]) <= 64
        ):
            return False
        for read in c["reads"]:
            path = read["path"]
            if not (
                path
                and all(type(i) is int and i in unit["site_ids"] for i in path)
                and count(read["rows"])
                and KEY.fullmatch(read["key"])
            ):
                return False
            seq = [report["calls"][i] for i in path]
            if not (
                seq[0]["caller"] == unit["entry"]
                and seq[-1]["callee"] == read["anchor"] in unit["anchors"]
                and all(a["callee"] == b["caller"] for a, b in zip(seq, seq[1:]))
            ):
                return False
        for b in c["branches"]:
            if not (
                count(b["jumped"])
                and count(b["fell_through"])
                and b["jumped"] + b["fell_through"] > 0
                and all(count(b[k]) for k in ("target", "next", "offset"))
                and b["method"].partition(".")[0] in report["classes"]
            ):
                return False
            targets = [
                int(v.split(":")[1])
                for at, t, v in report["facts"].get(b["method"], [])
                if t == "jump" and at == b["offset"]
            ]
            if targets and targets != [b["target"]]:
                return False
        for f in c["callbacks"]:
            if not (
                count(f["calls"])
                and count(f["returns"])
                and f["calls"] >= f["returns"]
                and any(
                    s["caller"] == unit["entry"]
                    and s.get("target") == f["method"]
                    and s["offset"] == f["offset"]
                    and s.get("role") == f["role"]
                    and s["status"] == "consumed"
                    for s in report.get("functions", {}).get("sites", [])
                )
            ):
                return False
        if compared_rows:
            mapped = [f for f in c["callbacks"] if f["role"] == "map"]
            if not (
                local
                and "operator" in item
                and type(c.get("projection_matches")) is bool
                and c["outcome"] == "returned"
                and len(mapped) == 1
                and count(c["result_rows"])
                and mapped[0]["returns"] == mapped[0]["calls"] == c["result_rows"]
                and (not c["operator_matches"] or c["projection_matches"])
            ):
                return False
        comparisons = c["comparisons"]
        steps = [
            (e["method"], e["offset"], e["kind"], e["observed_count"])
            for e in comparisons
            if e["kind"] in step_checks.KINDS and e["match"] is True
        ]
        if not step_checks.valid(
            allowed,
            steps,
            [(v["path"], v["rows"]) for v in c["reads"]],
            c["outcome"] == "returned",
        ):
            return False
        if len({(x["method"], x["offset"], x["kind"]) for x in comparisons}) != len(
            comparisons
        ):
            return False
        if not all(
            type(e["match"]) is bool
            and e["kind"] in step_checks.KINDS | {"choice", "arguments", "callback"}
            and count(e["offset"])
            and count(e["expected_count"])
            and count(e["observed_count"])
            and (not e["match"] or e["observed_count"] == e["expected_count"])
            for e in comparisons
        ):
            return False
        if local and "operator" in item and type(c.get("operator_matches")) is not bool:
            return False
        if c["status"] == "match":
            claimed = {
                (t["kind"], t["method"], t["offset"]): t["observed_count"]
                for t in comparisons
                if t["kind"] in ("choice", "callback")
            }
            aligned = {
                ("choice", b["method"], b["offset"]): b["jumped"] + b["fell_through"]
                for b in c["branches"]
                if b["verified"] is True
            }
            aligned.update(
                {
                    ("callback", f["method"], f["offset"]): f["returns"]
                    for f in c["callbacks"]
                    if f["returns"] and f["verified"] is True
                }
            )
            if claimed != aligned:
                return False
        path_ok = all(t["match"] is True for t in comparisons) and all(
            t["verified"] is True for t in c["callbacks"]
        )
        if c["path_matches"] is not (path_ok if comparisons else None):
            return False
        passed = (
            c["original_matches"] is True
            and c["observed_matches"] is True
            and path_ok
            and c.get("operator_matches", True) is True
            and c.get("projection_matches", True) is True
        )
        if c["status"] != ("match" if passed else "different"):
            return False
    return True


def display_groups(item):
    """Only the synthetic grouped-double oracle encodes its result as exact bits."""
    if item["source"]["kind"] != "synthetic":
        return {}
    result = {}
    for c in item["cases"]:
        if (
            c["status"] != "match"
            or c["outcome"] != "returned"
            or not any(
                e["method"] == item["entry"]
                and e["kind"] == "merge"
                and e["match"] is True
                for e in c["comparisons"]
            )
        ):
            continue
        parts = []
        for pair in c["synthetic_result"].split(","):
            key, _, bits = pair.partition("=")
            if not key or not re.fullmatch("[0-9a-f]{1,16}", bits):
                break
            (number,) = struct.unpack(">d", bytes.fromhex(bits.zfill(16)))
            if not math.isfinite(number):
                break
            parts.append(f"{key} = {number}")
        else:
            result[c["case"]] = "，".join(parts)
    return result


def earlier_comparison(current, previous):
    """Preserve separate backend versions and query references for the prior run."""
    now, old = current["source"], previous["source"]
    if (
        now["kind"] != "sqlite_snapshot"
        or old["kind"] != "sqlite_snapshot"
        or "paired_contract" in now
        or "paired_contract" not in old
        or current["draft"] != previous["draft"]
        or any(
            now[k] != old[k] for k in ("snapshot", "identity", "object", "environment")
        )
        or current.get("operator", {}).get("revision")
        != previous.get("operator", {}).get("revision")
    ):
        return
    return dict(
        revision=digest(previous),
        accepted=old["accepted"],
        backends=old["backends"],
        backend_changed=now["backends"] != old["backends"],
        references=[v["reference"] for v in old["receipts"]],
        paired_references=old["paired_references"],
        paired_contract=old["paired_contract"],
    )


def project(items, report, unit, ir, check):
    verified = []
    previous = None
    for item in items:
        try:
            if set(item) == {"previous_pair"}:
                candidate = item["previous_pair"]
                if consistent(candidate, report, unit, ir, check):
                    previous = candidate
                continue
            if consistent(item, report, unit, ir, check):
                row = dict(item, revision=digest(item))
                if "backend_check" in item.get("operator", {}):
                    row["backend_check_sha256"] = digest(
                        item["operator"]["backend_check"]
                    )
                if "boundary" in item.get("operator", {}):
                    row["projection_examples"] = selector_boundary.examples()
                if "decision_experiment" in item:
                    row["decision_examples"] = decision_cases.receipt(
                        item, report, unit, check
                    )
                if "threshold_experiment" in item:
                    row["threshold_examples"] = thresholds.receipt(
                        item, report, unit, check
                    )
                if "predicate_experiment" in item:
                    row["predicate_examples"] = scalar_predicate.receipt(
                        item, report, unit, check
                    )
                if "predicate_use_experiment" in item:
                    row["predicate_examples"]["usage"] = predicate_use.receipt(
                        item, report, unit, check
                    )
                if display := display_groups(item):
                    row["grouped_results"] = display
                contrasts = argument_evidence.checked(item, report, unit)
                if contrasts:
                    row["argument_contrasts"] = contrasts
                verified.append(row)
        except (TypeError, KeyError, IndexError, ValueError, AttributeError):
            continue
    if previous:
        for row in verified:
            if old := earlier_comparison(row, previous):
                row["prior_comparison"] = old
    return sorted(verified, key=lambda i: i["source"]["kind"])
