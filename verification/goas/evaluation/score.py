"""Score a frozen GOAS discovery report. The scanner never imports this module."""

from collections import Counter
import json
from pathlib import Path
import sys

TRUTH = Path(__file__).resolve().parents[1] / "ground-truth"


def truth(name):
    return json.loads((TRUTH / (name + ".json")).read_text())


def short(signature):
    return signature.split(":")[0].removeprefix("goas/")


def score(report):
    if report["schema"] != "akg.discovery/1" or report["executable"] is not False:
        raise ValueError("unexpected report")
    graph = truth("call-graph")
    anchors = truth("bus-anchors")
    signatures = {
        f"BusReader.{key}": anchors["owner"]
        + "."
        + method
        + ":"
        + anchors["descriptor"]
        for key, method in anchors["methods"].items()
    }
    reached = set(signatures)
    while True:
        before = len(reached)
        reached.update(k for k, dest in graph.items() if reached.intersection(dest))
        if len(reached) == before:
            break
    expected = Counter(
        (src, dst) for src, dest in graph.items() for dst in dest if dst in reached
    )
    expected.update(signatures.items())
    sites = report["calls"]
    actual = Counter(
        (
            short(s["caller"]),
            s["callee"] if s["callee"] in signatures.values() else short(s["callee"]),
        )
        for s in sites
    )
    units = truth("business-units")
    entries = Counter("Analysis." + m for m in units.values())
    found = Counter(short(u["entry"]) for u in report["units"])
    lineage = truth("data-lineage")
    ok = True
    for label, predicted, reference in [
        ("edges", actual, expected),
        ("entries", found, entries),
    ]:
        print(
            label,
            "matched",
            (predicted & reference).total(),
            "predicted",
            predicted.total(),
            "reference",
            reference.total(),
        )
        if predicted != reference:
            print("missing", reference - predicted, "extra", predicted - reference)
            ok = False
    for key, method in units.items():
        matches = [
            u for u in report["units"] if short(u["entry"]) == "Analysis." + method
        ]
        if len(matches) != 1:
            ok = False
            continue
        unit = matches[0]
        sources = {
            short(sites[i]["caller"]).split(".")[1]
            for i in unit["site_ids"]
            if sites[i]["caller"].startswith("goas/Repository.")
        }
        if sorted(sources) != lineage[key]:
            print(key, "source mismatch", sorted(sources))
            ok = False
    if not ok:
        raise SystemExit(1)
    print("Potential source sets matched:", len(units))


if __name__ == "__main__":
    score(json.loads(Path(sys.argv[1]).read_text()))
