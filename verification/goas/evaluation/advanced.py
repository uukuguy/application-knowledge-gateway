"""Build paired GOAS extensions. Keep annotated misses distinct from recovered units."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

from .verify import BUILD, ROOT, TARGET, check, compile_to, run, truth
from analyzer.receive import unpack
from analyzer.discover import identify

OUT = BUILD / "advanced"


def evaluate(threshold, source, expected):
    app = OUT / f"goas-advanced-{threshold}.jar"
    dependencies = [
        TARGET / f"goas-{name}.jar"
        for name in ("common", "domain", "repository", "service")
    ]
    runtime = [*dependencies, BUILD / "offline.jar"]
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        java = folder / "Operations.java"
        java.write_text(source)
        classes = folder / "classes"
        compile_to(classes, [java, "advanced/AdvancedRunner.java"], runtime)
        with ZipFile(app, "w") as jar:
            for path in sorted((classes / "goas").rglob("*.class")):
                jar.writestr(
                    ZipInfo(path.relative_to(classes).as_posix()), path.read_bytes()
                )
        driver = OUT / "offline-advanced.jar"
        with ZipFile(driver, "w") as jar:
            for path in sorted((classes / "fixture").rglob("*.class")):
                jar.writestr(
                    ZipInfo(path.relative_to(classes).as_posix()), path.read_bytes()
                )
        cp = os.pathsep.join(map(str, [app, *runtime, driver]))
        with ZipFile(OUT / f"goas-target-{threshold}.zip", "w") as target:
            for path in [app, *dependencies]:
                target.writestr(ZipInfo(path.name), path.read_bytes())
        for case in expected["cases"]:
            files = ["fixtures/base.properties"]
            if case["input"] != "base":
                files.append(f"fixtures/{case['input']}.properties")
            output = run(
                "java",
                "-cp",
                cp,
                "fixture.AdvancedRunner",
                str(case["absolute"]).lower(),
                *files,
            )
            check(
                output.splitlines(),
                [case[f"selected{threshold}"], *case["other"]],
                case["input"],
            )
        package = folder / "scan.json"
        cmd = [sys.executable, "-I", ROOT.parents[1] / "dist/akg-scan.pyz", app]
        for dep in dependencies:
            cmd.extend(["--dep", dep])
        subprocess.run([*cmd, "--facts", "-o", package], check=True)
        raw = package.read_bytes()
        snapshot = unpack(raw)
        (OUT / f"field-{threshold}.json").write_bytes(raw)
    report = identify(
        snapshot,
        (ROOT / "anchors.txt").read_text().splitlines(),
        ["dcloud/", "com/alibaba/"],
    )
    (OUT / f"report-{threshold}.json").write_text(json.dumps(report, indent=2))
    found = {u["entry"].split(".")[1].split(":")[0] for u in report["units"]}
    entries = expected["entries"]
    check(found, {entries[k] for k in ("B11", "B12", "B14")}, "explicit boundaries")
    gaps = {
        (g["kind"], g.get("caller", "").split(":")[0].split(".")[-1])
        for g in report["gaps"]
    }
    required = {
        ("reflection", "reflectedFlow"),
        ("dynamic_site", "asyncBalance"),
        ("unresolved_dispatch", "selectedLines"),
    }
    check(required - gaps, set(), "unresolved calls")
    check(
        sum(s["caller"] == s["callee"] and ".sum:" in s["caller"] for s in snapshot[3]),
        2,
        "recursive sites",
    )
    print(
        threshold,
        "identified",
        sorted(found),
        "unresolved",
        sorted(set(entries.values()) - found),
    )
    facts = snapshot[5]
    prefix = "goas/advanced/Operations"
    selected = next(u for u in report["units"] if ".selectedLines:" in u["entry"])
    policies = selected["possible_implementations"][prefix + "$Selection.accept:(I)Z"]
    check(len(policies), 2, "possible strategies")
    for method in policies:
        check(
            [v for _, k, v in facts[method] if k == "return_if"],
            ["ge:" + str(threshold)],
            "policy threshold",
        )
    limit = facts[prefix + ".effectiveLimit:()I"]
    check(
        [v for _, k, v in limit if k == "parse_fallback"],
        ["index_0:index_1:number_format"],
        "parse fallback",
    )
    return snapshot


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    source = (ROOT / "advanced/Operations.java").read_text()
    check(source.count(">= 90;"), 2, "policy constants")
    expected = truth("advanced")
    baseline = evaluate(90, source, expected)
    changed = evaluate(91, source.replace(">= 90;", ">= 91;"), expected)
    check(baseline[2:5], changed[2:5], "same declarations, sites and gaps")
    check(
        {k for k in baseline[1] if baseline[1][k] != changed[1][k]},
        {"goas/advanced/Operations$Positive", "goas/advanced/Operations$Absolute"},
        "changed class identities",
    )
    changed_methods = {m for m in baseline[5] if baseline[5][m] != changed[5][m]}
    check(
        changed_methods,
        {
            "goas/advanced/Operations$" + name + ".accept:(I)Z"
            for name in ("Positive", "Absolute")
        },
        "localized differences",
    )
    print("Verified policy >= 90 vs >= 91 and fallback index 0 to 1")
    print(
        "OK: 2 thresholds x 3 cases x 6 outputs, identical call sites, changed results"
    )


if __name__ == "__main__":
    main()
