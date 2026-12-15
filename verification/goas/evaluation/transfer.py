"""End-to-end control: a standalone scanner and a separate JDK-free receiving process."""

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from workbench.drafts import Drafts
from workbench.graph import build_graph

ROOT = Path(__file__).resolve().parents[3]
GOAS = ROOT / "verification/goas"
BUILD = GOAS / "build"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def run():
    with TemporaryDirectory() as tmp:
        field = Path(tmp) / "field"
        home = Path(tmp) / "home"
        field.mkdir()
        home.mkdir()
        tool = shutil.copy(ROOT / "dist/akg-scan.pyz", field)
        with ZipFile(tool) as archive:
            check(
                all(name.endswith(".py") for name in archive.namelist()),
                "foreign payload",
            )
        for jar in (BUILD / "artifacts").glob("goas-*.jar"):
            shutil.copy(jar, field)
        args = [sys.executable, "-I", "akg-scan.pyz", "goas-web.jar"]
        for name in ("common", "domain", "repository", "service"):
            args.extend(["--dep", f"goas-{name}.jar"])
        subprocess.run([*args, "-o", "field.json"], cwd=field, check=True)
        package = home / "field.json"
        shutil.copy(field / "field.json", package)
        shutil.rmtree(field)
        raw = package.read_bytes()
        check(
            b"fixture.Runner" not in raw
            and b"ground-truth" not in raw
            and b"InvokeDynamic" not in raw
            and str(ROOT).encode() not in raw,
            "unexpected metadata",
        )
        fingerprint = sha256(raw).hexdigest()
        shutil.copy(GOAS / "anchors.txt", home)
        env = dict(
            os.environ,
            PATH="",
            PYTHONPATH=os.pathsep.join([str(ROOT), str(ROOT / "src")]),
        )
        cmd = [
            sys.executable,
            "-m",
            "analyzer.receive",
            "field.json",
            "--anchors",
            "anchors.txt",
            "--external",
            "dcloud/",
            "--external",
            "com/alibaba/",
            "--sha256",
            fingerprint,
        ]

        def invoke(*extra):
            result = subprocess.run(
                cmd + list(extra), cwd=home, env=env, capture_output=True
            )
            if result.returncode:
                raise ValueError(result.stderr.decode() or "partial coverage")
            return json.loads(result.stdout)

        first = invoke()
        report = home / "report.json"
        report.write_text(json.dumps(first))
        subprocess.run(
            [sys.executable, Path(__file__).with_name("score.py"), report], check=True
        )
        opts = ["--namespace", "goas", "--draft-dir", "state"]
        created = invoke(*opts)
        check(
            created.pop("import")["inserted"] == 10 and created == first,
            "import changed discovery",
        )
        store = Drafts(home / "state")
        key = store.list()[0]["id"]
        record = store.get(key)
        record["document"]["knowledge"]["title"] = "人工复核"
        store.save(record)
        check(
            invoke(*opts)["import"]["existing"] == 10 and len(store.list()) == 10,
            "duplicate",
        )
        check(
            store.get(key)["document"]["knowledge"]["title"] == "人工复核",
            "draft overwritten",
        )
        graph = build_graph(store.documents())
        tools = [
            n for n in graph["nodes"] if n["kind"] == "tool" and n["code"] == "goas"
        ]
        check(
            len(tools) == 4 and not any(n["contract"] for n in tools),
            "wrong operation count",
        )
        check(not graph["executable"], "unexpected authorization")
        print(
            "OK: no Java in receiving PATH, 10 drafts, 4 shared tools, edit preserved"
        )
        shutil.copy(package, BUILD / "field.json")
        shutil.copy(report, BUILD / "discovery.json")


if __name__ == "__main__":
    run()
