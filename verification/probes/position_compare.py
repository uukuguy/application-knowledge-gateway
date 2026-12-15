"""Check whether different field hypotheses explain exactly the same masked Java observations."""

import argparse
from collections import Counter
import json
from pathlib import Path

from akg.knowledge import digest
from analyzer.evidence_file import read
from analyzer.position_evidence import evaluate
from analyzer.semantic import annotations
from .guard import check


def marginal(table):
    return [Counter(col) for col in zip(*table, strict=True)]


def compare(report, catalog, baseline, first, second):
    audits = [baseline, first, second]
    same = (
        "report",
        "catalog",
        "profile",
        "model",
        "grounding",
        "prompt_sha256",
        "expression_schema",
    )
    for data in audits:
        check(
            all(data[k] == baseline[k] for k in same)
            and data["masked"] is True
            and data["context_chars"] == 0
            and data["prior"] is None
            and not {"metric_inputs", "runtime"}.intersection(data),
            "different model or source context",
        )
    check("position_trial" not in baseline, "need a baseline without sample hints")
    outcomes = [annotations(report, a, catalog) for a in audits]
    trials = [a["position_trial"] for a in (first, second)]
    for key in ("reader", "tables", "observer", "package"):
        check(
            trials[0][key] == trials[1][key],
            "different observations or catalog schemas",
        )
    counts = []
    for left, right in zip(trials[0]["batches"], trials[1]["batches"], strict=True):
        check(
            left["observed"] == right["observed"]
            and left["checks"] == right["checks"]
            and all(
                marginal(a) == marginal(b)
                for a, b in zip(left["references"], right["references"], strict=True)
            ),
            "changed rows, outcomes or reference distributions",
        )
        counts.append(len(left["checks"]))
    (shape, a), (other, b) = [evaluate(report, catalog, t, digest(t)) for t in trials]
    check(shape == other, "different selector shapes")
    entry = shape["entry"]
    alternatives = []
    for evidence, (notes, details) in zip([None, a, b], outcomes, strict=True):
        check(set(notes["notes"]) <= {entry}, "unexpected title on a different entry")
        item = details[entry]
        alternatives.append(
            dict(
                decision=item["decision"],
                title=notes["notes"].get(entry, {}).get("title"),
                object=evidence and evidence["term"],
                fields=[evidence[r]["field"] for r in ("condition", "projection")]
                if evidence
                else [],
                audit=item["audit"],
            )
        )
    return dict(
        schema="akg.synthetic-position-contrast/1",
        report=digest(report),
        profile=first["profile"],
        reader=shape["reader"],
        path=shape["path"],
        predicate=shape["predicate"],
        condition=shape["condition"],
        projection=shape["projection"],
        same_ordered_checks=counts,
        outcomes=alternatives,
        interpretation_conflict=(a["term"], a["condition"], a["projection"])
        != (b["term"], b["condition"], b["projection"]),
        selected_mapping=None,
        synthetic=True,
        executable=False,
        published=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "catalog", "baseline", "first", "second"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    try:
        result = compare(
            *(
                read(path)
                for path in (
                    args.report,
                    args.catalog,
                    args.baseline,
                    args.first,
                    args.second,
                )
            )
        )
    except (
        OSError,
        KeyError,
        ValueError,
        TypeError,
        IndexError,
        AttributeError,
        RecursionError,
    ):
        parser.error("expected three replayable audits over the same masked input")
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
