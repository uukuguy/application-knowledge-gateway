"""Replay two blinded runs. Count changes in decisions, never infer semantic accuracy."""

import argparse
import json
from pathlib import Path

from analyzer.contextual import digest
from analyzer.semantic import annotations
from analyzer.logic_evidence import Evidence, counts


def compare(report, catalog, baseline, treatment):
    # Digests include the exact row and metric contracts, even their unused fields.
    fixed = (
        "report",
        "profile",
        "model",
        "prompt_sha256",
        "expression_schema",
        "grounding",
        "catalog",
        "metric_inputs",
        "scope_policy",
        "scope_review",
        "prior",
        "context_chars",
        "context_digest",
        "masked",
        "argument_policy",
    )
    if (
        "runtime" in baseline
        or "runtime" not in treatment
        or baseline["masked"] is not True
        or baseline["context_chars"]
        or baseline["prior"] is not None
        or digest([baseline.get(k) for k in fixed])
        != digest([treatment.get(k) for k in fixed])
    ):
        raise ValueError("requires matched blind static and synthetic trial audits")
    by_unit = {u["entry"]: i for i, u in enumerate(report["units"])}

    def replay(audit):
        notes, details = annotations(report, audit, catalog)
        return dict(
            audit=digest(audit),
            proposed=[r["id"] for r in audit["items"] if r["decision"] == "suggest"],
            kept=sorted(by_unit[k] for k in notes["notes"]),
            reviewed=sorted(
                by_unit[k]
                for k, d in details.items()
                if d.get("title_check", {}).get("first_conflict")
            ),
            format_retries=sum(
                len(s.get("format_retries", [])) for s in audit["stages"]
            ),
        )

    before, after = replay(baseline), replay(treatment)
    left, right = set(before["kept"]), set(after["kept"])
    return dict(
        static=before,
        runtime=after,
        trials=treatment["runtime_sha256"],
        report=baseline["report"],
        gained=sorted(right - left),
        lost=sorted(left - right),
        changed_title=[
            i
            for i in sorted(left & right)
            if baseline["items"][i]["title"] != treatment["items"][i]["title"]
        ],
        neither=sorted(set(by_unit.values()) - left - right),
    )


def accumulate(report, catalog, baseline, treatment):
    """Retain every discovered entry. Keep both audits as hypotheses, never as facts."""
    paired = compare(report, catalog, baseline, treatment)
    ledger = Evidence(report, catalog, baseline["metric_inputs"])
    original = ledger.snapshot()
    ledger.add(treatment["runtime"], paired["trials"])
    result = ledger.snapshot()
    candidates = []
    for i, (before, after) in enumerate(
        zip(original["units"], result["units"], strict=True)
    ):
        if before["logic"] != after["logic"]:
            raise ValueError("runtime changed static IR")
        citations = [
            paired[k]["audit"] for k in ("static", "runtime") if i in paired[k]["kept"]
        ]
        candidates.append(
            dict(
                id=i,
                logic=digest(after["logic"]),
                hypothesis_audits=citations,
                observed=len(after["samples"]),
                review_required=after["review_required"],
            )
        )
    return dict(
        schema="akg.cumulative-comparison/1",
        comparison=paired,
        static=counts(original),
        cumulative=counts(result),
        snapshot=digest(result),
        candidates=candidates,
        retained_after_abstention=paired["lost"],
        executable=False,
        synthetic=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("report", "catalog", "static", "runtime"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--cumulative", action="store_true")
    args = parser.parse_args()
    result = (accumulate if args.cumulative else compare)(
        *(
            json.loads(p.read_text())
            for p in (args.report, args.catalog, args.static, args.runtime)
        )
    )
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
