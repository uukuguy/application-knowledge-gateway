"""Build and execute only the repository's synthetic Java fixture in isolation."""

from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZipInfo

from analyzer.discover import identify
from analyzer.receive import unpack

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
ANCHORS = (ROOT / "anchors.txt").read_text().splitlines()
CATALOG = json.loads((ROOT / "catalog.json").read_text())


def build(folder, edits=()):
    src = folder / "java"
    classes = folder / "classes"
    src.mkdir(parents=True, exist_ok=True)
    classes.mkdir(exist_ok=True)
    for path in sorted((ROOT / "java").glob("*.java")):
        text = path.read_text()
        for name, before, after in edits:
            if path.stem == name:
                if text.count(before) != 1:
                    raise ValueError("expected exactly one controlled substitution")
                text = text.replace(before, after)
        (src / path.name).write_text(text)
    subprocess.run(
        [
            "javac",
            "--release",
            "8",
            "-encoding",
            "UTF-8",
            "-g:none",
            "-proc:none",
            "-Xlint:-options",
            "-classpath",
            classes,
            "-d",
            classes,
            *sorted(src.glob("*.java")),
        ],
        check=True,
    )
    for jar, items in (("app", ["U"]), ("lib", ["Port", "W"])):
        with ZipFile(folder / (jar + ".jar"), "w") as z:
            for name in items:
                relative = "sandbox/q/" + name + ".class"
                z.writestr(ZipInfo(relative), (classes / relative).read_bytes())


def scan(folder, policy=ROOT / "policy.json"):
    path = folder / "transfer.json"
    if path.exists():
        path.unlink()
    cmd = [
        sys.executable,
        "-I",
        ROOT.parents[1] / "dist/akg-scan.pyz",
        folder / "app.jar",
        "--dep",
        folder / "lib.jar",
        "--query-policy",
        policy,
        "-o",
        path,
    ]
    result = subprocess.run(cmd, check=True, capture_output=True, text=True)
    raw = path.read_bytes()
    sha = sha256(raw).hexdigest()
    if sha not in result.stdout:
        raise AssertionError("unexpected transfer receipt")
    snapshot = unpack(raw, sha)
    report = identify(snapshot, ANCHORS)
    report["package_sha256"] = sha
    return report


def run(folder, cases):
    args = [str(v) for row in cases for v in row]
    result = subprocess.run(
        ["java", "-cp", folder / "classes", "sandbox.q.Runner", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    data = [int(x) for x in result.stdout.splitlines()]
    if len(data) != 3 * len(cases):
        raise AssertionError("incomplete fixture output")
    return [tuple(data[i : i + 3]) for i in range(0, len(data), 3)]


VARIANTS = {
    "base": [],
    "exclusive": [("W", "start_day <= ?", "start_day < ?")],
    "swap": [("W", 'batch_no = ?", s, m, n', 'batch_no = ?", s, n, m')],
    "return": [("U", "c[0].isEmpty() ? c[1] : c[0]", "c[1].isEmpty() ? c[0] : c[1]")],
}


@cache
def versions():
    results = {}
    for key, changes in VARIANTS.items():
        folder = BUILD / key
        build(folder, changes)
        report = scan(folder)
        (folder / "report.json").write_text(json.dumps(report, indent=2))
        results[key] = report
    return results
