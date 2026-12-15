"""Offline replay of frozen paired model trials. No endpoint or live draft writes."""

from contextlib import redirect_stdout
from io import StringIO
from shutil import copyfile

from akg.knowledge import digest
from analyzer.field import encode
from analyzer.boundary_review import inspect, comparison_inputs
from verification.probes.guard import check
from . import site_compare
from .compare_summary import STAGES, review_stats
from .site_directory import offline_root
from .site_review import read


def replay_models(root, work, ref):
    package = read(root / "model-comparison.json")
    checks = read(root / "model-checks.json")
    check(
        digest(package)
        == "1199e3c7927764b12d0325afdd63c6430f4c9270318b07608cc52f55007484d8"
        and digest(checks)
        == "42742de998bc62501b531803237dda8b68522cde55b82c81f3ed2b53c63e5f7c",
        "model evidence drift",
    )
    check(
        all(package[k] == ref[k] for k in ("snapshot", "receipt")),
        "wrong model evidence",
    )
    for name in ("reference.json", "business-metadata.json"):
        copyfile(root / name, work / name)
    for name in ("trial.json", "snapshot.json"):
        copyfile(root / "goas" / name, work / "build" / name)
    (work / "build/fixture").mkdir()
    copyfile(root / "goas/scan.json", work / "build/fixture/states.json")
    report = read(work / "build/report.json")
    trial = read(work / "build/trial.json")
    receipt = read(work / "site.json")
    request = site_compare.review.requests(report, receipt["catalog"])
    site_compare.attach(request, receipt["bus_evidence"])
    findings = {}
    for key, port in (("8015", "8015"), ("8016", "8016"), ("q2", "8016")):
        run = package["runs"][key]
        out = work / key / "review"
        out.mkdir(parents=True)
        for stage in STAGES:
            (out / (stage + ".json")).write_bytes(encode(run["stages"][stage]))
            (out / (stage + ".timing.json")).write_bytes(encode(run["timings"][stage]))
        with redirect_stdout(StringIO()):
            site_compare.main(port, True, base=work, out=out)
        review_stats(out, port, expected_graph=checks["graph"][key])
        findings[key] = inspect(report, request, trial, run["stages"])
        modes = dict(run["discovery"])
        if key == "8016":
            modes.update(checks["checks"])
        for mode, audit in modes.items():
            directory = out.parent / mode
            directory.mkdir()
            name = "bus_objects" if mode == "objects" else "bus_metrics"
            (directory / (name + ".json")).write_bytes(encode(audit))
            token = offline_root.set(directory)
            try:
                with redirect_stdout(StringIO()):
                    site_compare.discovery(port, True, mode, base=work)
            finally:
                offline_root.reset(token)
        print("verified", key, "discovery", len(modes))

    (work / "boundary-review.json").write_bytes(encode(findings))
    for key, result in findings.items():
        print(
            "review",
            key,
            [(x["unit"], x["reason"]) for x in result["boundaries"]],
            "fields",
            [(x["stage"], x["unit"]) for x in result["fields"]],
        )
    print("review digest", digest(findings))

    control, treatment = comparison_inputs(report, request, trial)
    for name, data in (("static", control), ("observed", treatment)):
        raw = encode(data)
        check(
            all(
                u["entry"].encode() not in raw
                and u["entry"].split(":")[0].encode() not in raw
                for u in report["units"]
            ),
            "entry leakage",
        )
        (work / ("boundary-" + name + ".json")).write_bytes(raw)
        print(
            "prepared",
            name,
            len(data["items"]),
            sum("synthetic" in r for r in data["items"]),
            len(raw),
            digest(data)[:12],
        )
