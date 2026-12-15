"""Build an additive five-JAR GOAS variant, then scan without running the target."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
MODULES = dict(
    common=("BusReader", "LineReader"),
    domain=("Rules", "LineCount"),
    repository=("Repository", "LineRepository"),
    service=("Analysis", "LineAnalysis"),
    web=("Report", "LineReport"),
)
PINS = dict(
    sdk="c0b056c73ed999c60660aafb1ab8cb35578c297bd1109ee3700f8dbc8c7d5a84",
    fastjson="a8d60b43d571da6b5284e1aa809d4a8950c0eb00fc6056d58cb2ed0de96b6b62",
    client="75b0db59b95a5893d802347b0a65e3ba79eef885333f6de668ffaa0086e4cc89",
)


def compile_to(folder, deps, sources):
    folder.mkdir()
    subprocess.run(
        [
            "javac",
            "--release",
            "8",
            "-proc:none",
            "-g:none",
            "-Xlint:-options",
            "-cp",
            os.pathsep.join(map(str, deps)) or str(folder),
            "-d",
            folder,
            *sources,
        ],
        check=True,
    )


def build():
    os.umask(0o077)
    root = Path(os.environ["OUT"]).resolve()
    if root.is_relative_to(Path.cwd()) or root.exists():
        raise ValueError("choose a new external directory")
    sdk = Path(os.environ["SDK_DIR"])
    libs = [sdk / "measure-data-service.jar", sdk / "lib/fastjson-1.2.30.jar"]
    client = Path(os.environ["BUS_BUNDLE"]) / "artifacts/bus-access-client-0.2.0.jar"
    for name, file in zip(PINS, [*libs, client], strict=True):
        if sha256(file.read_bytes()).hexdigest() != PINS[name]:
            raise ValueError(f"unverified {name}")
    root.mkdir()
    descriptor = (
        Path(os.environ["BUS_BUNDLE"])
        / "descriptors/acline-dev-measure-synthetic-v1.json"
    )
    (root / "descriptor.json").write_bytes(descriptor.read_bytes())
    src = sorted((BASE / "source").glob("*.java"))
    compile_to(root / "base", libs, src)
    compile_to(root / "enhanced", libs, src + sorted(HERE.glob("Line*.java")))
    jars = {}
    for module, (old, new) in MODULES.items():
        jar = root / f"goas-{module}.jar"
        with ZipFile(jar, "x") as z:
            for name in (old, new):
                path = f"goas/{name}.class"
                data = (root / "enhanced" / path).read_bytes()
                if name == old and (root / "base" / path).read_bytes() != data:
                    raise ValueError("original class changed")
                z.writestr(ZipInfo(path), data)
        jars[module] = jar
    compile_to(root / "reference", [*libs, *jars.values()], [HERE / "Reference.java"])
    compile_to(
        root / "independent",
        [client],
        [HERE / "LineCount.java", HERE / "Standalone.java"],
    )
    if (root / "independent/goas/LineCount.class").read_bytes() != (
        root / "enhanced/goas/LineCount.class"
    ).read_bytes():
        raise ValueError("independent logic drift")
    scan = root / "scan.json"
    cmd = [sys.executable, "-I", "dist/akg-scan.pyz", jars["web"], "-o", scan]
    for name, jar in jars.items():
        if name != "web":
            cmd.extend(["--dep", jar])
    subprocess.run(cmd, check=True)
    report = subprocess.check_output(
        [
            sys.executable,
            "-m",
            "analyzer.receive",
            scan,
            "--anchors",
            BASE / "anchors.txt",
            "--external",
            "dcloud/",
            "--external",
            "com/alibaba/",
            "--sha256",
            sha256(scan.read_bytes()).hexdigest(),
        ]
    )
    (root / "report.json").write_bytes(report)
    doc = json.loads(report)
    calls = {(c["caller"], c["callee"]) for c in doc["calls"]}
    params = ":(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;JJIII)"
    chain = [
        "goas/LineReport.window" + params + "I",
        "goas/LineAnalysis.returned" + params + "I",
        "goas/LineRepository.records" + params + "Ljava/util/Map;",
        "goas/LineReader.read" + params + "Lcom/alibaba/fastjson/JSONObject;",
        "dcloud/bigdata/measure/DevMeasureHis.AclineDevMeasure:(Ldcloud/bigdata/measure/MeasDataRequest;)Lcom/alibaba/fastjson/JSONObject;",
    ]
    if not set(zip(chain, chain[1:])) <= calls or chain[0] not in {
        u["entry"] for u in doc["units"]
    }:
        raise ValueError("missing window candidate or static path")
    print(
        "original classes unchanged, 4 edges recovered",
        len(doc["units"]),
        "candidates",
        sha256(report).hexdigest()[:12],
    )


if __name__ == "__main__":
    build()
