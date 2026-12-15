"""Offline regression for masked requests. No network, runtime rows or answer keys."""

from hashlib import sha256
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path

from .verify import BUILD, ROOT, TARGET, check
from analyzer.receive import unpack
from analyzer.discover import identify
from analyzer.semantic import request_data


def main():
    out = BUILD / "masked"
    out.mkdir(exist_ok=True)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        keys = folder / "identifiers"
        names = {
            line.split("=", 1)[0]
            for line in (ROOT / "fixtures/base.properties").read_text().splitlines()
        }
        keys.write_text("\n".join(sorted(names)))
        base = [
            sys.executable,
            "-I",
            ROOT.parents[1] / "dist/akg-scan.pyz",
            TARGET / "goas-web.jar",
        ]
        for module in ("common", "domain", "repository", "service"):
            base.extend(["--dep", TARGET / f"goas-{module}.jar"])
        for name, flags in [
            ("calls", []),
            ("logic", ["--facts"]),
            ("keys", ["--facts", "--allow-keys", keys]),
        ]:
            payload = folder / (name + ".json")
            subprocess.run([*base, *flags, "-o", payload], check=True)
            raw = payload.read_bytes()
            snapshot = unpack(raw)
            report = identify(
                snapshot,
                (ROOT / "anchors.txt").read_text().splitlines(),
                ["dcloud/", "com/alibaba/"],
            )
            report["package_sha256"] = sha256(raw).hexdigest()
            data = request_data(report, mask=True)
            text = json.dumps(data)
            if any(
                secret in text
                for secret in [
                    "goas/",
                    "Analysis.",
                    "missing rating",
                    "ground-truth",
                    "logic_ir",
                ]
            ):
                raise ValueError("masked evidence leak")
            check(len(data["candidates"]), 10, "same entry set size")
            if name == "calls":
                control = data["sites"]
                entries = [u["entry"] for u in report["units"]]
                check("observations" in data, False, "baseline")
            else:
                check([u["entry"] for u in report["units"]], entries, "same entries")
                check(data["sites"], control, "same masked calls")
                rows = [row for block in data["observations"].values() for row in block]
                args = {v for _, k, v in rows if k == "string_argument"}
                check(args, names if name == "keys" else set(), "allowlist")
                tests = [v.rsplit(":", 1)[0] for _, k, v in rows if k == "scaled_skip"]
                check(tests, ["abs_x*10:lt:y*9"], "scaled comparison")
            (out / (name + ".json")).write_text(json.dumps(report, indent=2))
            print(name, len(data["sites"]), "sites, masked projection OK")


if __name__ == "__main__":
    main()
