"""Run the GOAS read on the trial host. Keep source values in the acquisition container."""

import json
import os
from pathlib import Path
from subprocess import Popen, PIPE
from .goas_rows import project


def main():
    os.umask(0o077)
    build = Path("/work/build")
    jars = [
        *sorted(build.glob("goas-*.jar")),
        build / "adapter.jar",
        Path("/sdk/SDK.jar"),
        Path("/sdk/FASTJSON.jar"),
    ]
    pins = json.loads((build / "national-build.json").read_bytes())
    from hashlib import sha256

    if len(jars) != 8 or any(
        sha256(p.read_bytes()).hexdigest() != pins[p.name]
        for p in jars
        if p.name != "adapter.jar"
    ):
        raise ValueError("unexpected SDK or GOAS build")
    with Popen(
        ["java", "-cp", os.pathsep.join(map(str, jars)), "trial.GoasBus"],
        stdin=PIPE,
        stdout=PIPE,
        text=True,
        env={"PATH": os.environ["PATH"]},
    ) as proc:
        method, source = proc.stdout.readline().split()
        if (method, source) != ("GeneratorDevMeasure", "units"):
            raise ValueError("unexpected GOAS read")
        os.environ.update(GOAS_METHOD=method, GOAS_SOURCE=source)
        from .gateway import measure

        gw = measure()

        rows = project(json.loads((gw.folder / "read.json").read_bytes()))
        result, _ = proc.communicate("\n".join(rows) + "\n", timeout=20)
        if proc.returncode or result.strip() != "GOAS status: 10 UNKNOWN":
            raise ValueError("unverified GOAS result")
    # Historical control only. It cannot produce a discovery catalog or site receipt.
    window = dict(
        method=method,
        source=source,
        metric_id=gw.metric,
        points=len(rows),
        source_calls=gw.state["source_calls"],
        business_quality=gw.state["business_quality"],
        unit=gw.state["unit"],
        result=result.strip(),
        power_column_supplied=False,
    )
    with Path("/work/window.json").open("x") as f:
        json.dump(window, f)
    print("control window", len(rows))


if __name__ == "__main__":
    main()
