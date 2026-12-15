"""Build a synthetic target, never run the external SDK."""
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1]))
from analyzer.calls import edges

BUILD = ROOT / "build"
TARGET = BUILD / "artifacts"
TRUTH = ROOT / "ground-truth"
MODULES = dict(common="BusReader", domain="Rules", repository="Repository",
               service="Analysis", web="Report")


def run(*args):
    return subprocess.run(args, cwd=ROOT, check=True, stdout=subprocess.PIPE,
                          text=True).stdout


def compile_to(folder, sources, deps=()):
    folder.mkdir(parents=True, exist_ok=True)
    run("javac", "--release", "8", "-proc:none", "-Xlint:-options", "-encoding", "UTF-8", "-g:none",
        "-classpath", os.pathsep.join(map(str, deps)) or str(folder),
        "-d", folder, *sources)


def build():
    from tempfile import TemporaryDirectory
    TARGET.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        mock, app = base / "mock", base / "app"
        compile_to(mock, [p for p in sorted((ROOT / "offline").glob("*.java")) if p.name != "Runner.java"])
        sdk = os.getenv("MEASURE_JAR")
        deps = [mock]
        if sdk:
            sdk = Path(sdk).resolve(strict=True)
            with ZipFile(sdk) as archive:
                for name in ("DevMeasureHis", "MeasDataRequest"):
                    archive.getinfo(f"dcloud/bigdata/measure/{name}.class")
            deps.insert(0, sdk)
        compile_to(app, sorted((ROOT / "source").glob("*.java")), deps)
        compile_to(mock, ["offline/Runner.java"], [mock, app])
        with ZipFile(BUILD / "offline.jar", "w") as out:
            for path in sorted(mock.rglob("*.class")):
                out.writestr(ZipInfo(path.relative_to(mock).as_posix()), path.read_bytes())
        for module, name in MODULES.items():
            entry = f"goas/{name}.class"
            with ZipFile(TARGET / f"goas-{module}.jar", "w") as out:
                out.writestr(ZipInfo(entry), (app / entry).read_bytes())
    print("compile dependency:", "external measure.jar" if sdk else "synthetic API")


def check(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label}: got {actual!r}, expected {expected!r}")


def verify():
    jars = sorted(TARGET.glob("*.jar"))
    check(len(jars), 5, "jar count")
    cp = os.pathsep.join(map(str, jars))
    for case in json.loads((TRUTH / "outputs.json").read_text()):
        files = ["fixtures/base.properties"]
        if case["name"] != "base":
            files.append("fixtures/" + case["name"] + ".properties")
        result = run("java", "-cp", cp + os.pathsep + str(BUILD / "offline.jar"),
                     "fixture.Runner", *case["args"], *files)
        check(result.splitlines(), case["values"], case["name"])
    graph = {}
    calls = {}
    for name in MODULES.values():
        dump = run("javap", "-classpath", cp, "-p", "-c", "-s", "goas." + name)
        for caller, offset, target in edges("goas/" + name, dump):
            if target.startswith("goas/"):
                if target.startswith("goas/BusReader.grid:"):
                    check(target.split(":")[1], "(Ljava/lang/String;)Ljava/lang/String;", "overload")
                graph.setdefault(short(caller), []).append(short(target))
            if target.startswith("dcloud/bigdata/measure/DevMeasureHis."):
                calls.setdefault(caller, []).append(target)

    check(graph, truth("call-graph"), "internal calls")
    anchor = truth("bus-anchors")
    expected = {}
    for name, method in anchor["methods"].items():
        arg = "Ljava/lang/String;" if name == "grid" else ""
        key = f"goas/BusReader.{name}:({arg})Ljava/lang/String;"
        expected[key] = [anchor["owner"] + "." + method + ":" + anchor["descriptor"]]
    check(calls, expected, "bus anchors")

    def sources(method):
        if method.startswith("Repository."):
            return {method.split(".")[1]}
        result = set()
        for child in graph.get(method, []):
            result.update(sources(child))
        return result

    units = truth("business-units")
    check(["Analysis." + m for m in units.values()], graph["Report.print"], "report order")
    check(set(units), set(truth("rules")), "rules")
    check({k: sorted(sources("Analysis." + v)) for k, v in units.items()},
          truth("data-lineage"), "potential sources")
    print(f"OK: {len(jars)} JARs, {len(calls)} anchors, {sum(map(len, graph.values()))} "
          f"internal edges, {len(units)} units, 3 x 10 outputs")


def short(signature):
    return signature.split(":")[0].removeprefix("goas/")


def truth(name):
    return json.loads((TRUTH / (name + ".json")).read_text())


if __name__ == "__main__":
    build()
    verify()
