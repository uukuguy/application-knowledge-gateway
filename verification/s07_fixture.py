"""Build only the checked-in, two-row synthetic S07 exercise in temporary storage."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

from akg.compare import FIELDS
from akg.knowledge import digest
from analyzer.discover import identify
from analyzer.field import collect
from analyzer.inventory import ENV
from analyzer.receive import unpack
from .synthetic import classify

BASE = Path(__file__).parent
TEXT = "Ljava/lang/String;"
ENTRY = f"demo/Inventory.decide:(Ldemo/Port;I{TEXT * 3})[{TEXT}"
CALLS = [
    dict(
        caller=f"demo/Lookup.row:(Ldemo/Port;I)[{TEXT}",
        offset=2,
        callee=f"demo/Port.read:(I)[{TEXT}",
    ),
    dict(
        caller=f"demo/State.flag:(Ldemo/Port;{TEXT}){TEXT}",
        offset=2,
        callee=f"demo/Port.read:({TEXT}){TEXT}",
    ),
]


def exercise():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        subprocess.run(
            ["javac", "-proc:none", "-d", tmp, BASE / "java/Inventory.java"],
            check=True,
            env=ENV,
        )

        def jar(name):
            path = root / (name + ".jar")
            with ZipFile(path, "w") as archive:
                entry = "demo/" + name + ".class"
                archive.writestr(ZipInfo(entry), (root / entry).read_bytes())
            return path

        app, lookup, state, port = (
            jar(name) for name in ("Inventory", "Lookup", "State", "Port")
        )
        artifacts = [sha256(p.read_bytes()).hexdigest() for p in (app, lookup, state)]
        sdk_artifacts = [sha256(port.read_bytes()).hexdigest()]
        package, sdk = collect(app, [lookup, state], logic=True), collect(port, [])
        lines = subprocess.check_output(
            ["java", "-cp", tmp, "demo.Exercise"], text=True, env=ENV
        ).splitlines()
    rows = [dict(zip(("id", *FIELDS), line.split("\t"), strict=True)) for line in lines]
    reference = json.loads((BASE / "reference.json").read_text())
    if rows != reference["rows"]:
        raise ValueError("Java fixture differs from the independent reference")
    candidate = classify(json.loads((BASE / "input.json").read_text()))
    report = identify(unpack(package), [s["callee"] for s in CALLS], ["demo/"])
    report["package_sha256"] = sha256(package).hexdigest()
    access = dict(
        role="fixture-reader",
        region="synthetic-A-B",
        row_scope="fixture-rows",
        view_revision="demo-v1",
    )

    def metadata(snapshot):
        return dict(
            sha256=digest(snapshot), generated_at="2026-01-02T09:00:00+08:00", **access
        )

    manifest = dict(
        schema="akg.s07.intake/1",
        sdk_origin="synthetic",
        scope=reference["scope"].copy(),
        artifacts=artifacts,
        sdk_artifacts=sdk_artifacts,
        effective_from="2026-01-01",
        effective_until="2026-01-03",
        deployment_ref="demo/deployment",
        implementation_ref="demo/fixture",
        config_ref="demo/config",
        view_ref="demo/view",
        definition_ref="demo/definition",
        arguments_ref="demo/arguments",
        branches_ref="demo/branches",
        access_ref="demo/role",
        entry=ENTRY,
        sites=[s.copy() for s in CALLS],
        report=digest(report),
        **access,
        reference=metadata(reference),
        candidate=metadata(candidate),
        holdout=dict(
            business_date="2026-01-02",
            region=access["region"],
            reservation_ref="demo/reserved",
        ),
    )
    return package, sdk, report, manifest, reference, candidate
