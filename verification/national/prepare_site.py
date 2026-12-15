"""Compile and observe synthetic GOAS in an offline container on the deployment host."""

from pathlib import Path
from verification.national.goas import SiteFixture, verify_build
from shutil import copytree
from verification.probes.discovery_run import observations
from analyzer.field import encode
from akg.knowledge import digest
import os


def main():
    os.umask(0o077)
    out = Path("/work/build")
    out.mkdir()
    root = out / "fixture"
    root.mkdir()
    env = SiteFixture(root)
    env.deps = [Path("/sdk/SDK.jar"), Path("/sdk/FASTJSON.jar")]
    env.runtime = out / "runtime"
    for package in ("fixture", "goas"):
        copytree(env.plain / package, env.runtime / package)
    verify_build(env, out, out / "site")
    trial, snapshot = observations(env)
    for name, v in dict(report=env.report, trial=trial, snapshot=snapshot).items():
        (out / (name + ".json")).write_bytes(encode(v))
    print("samples", sum(len(x["samples"]) for x in snapshot["units"]), digest(trial))


if __name__ == "__main__":
    main()
