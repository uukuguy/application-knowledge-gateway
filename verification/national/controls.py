"""Black-box controls for the fixed synthetic trial. No service client or raw measurements."""

import json
import os
import subprocess
from hashlib import sha256
from pathlib import Path

WINDOWS = (
    (10, 20, 30),
    (30, 20, 10),
    (10, 80, 30),
    (10, -90, 30),
    (0, 100),
    (0, 101),
    (101, 0),
    (0, 499, 10),
    (0, 500, 10),
    (0, 600),
)


HOLDOUT = (
    (41, -237, 137, 7, 29),
    (-31, 8, 130, -80, -4, 5),
    (193, 41, 310, -72, 15, 92, -16),
    (22, 22, 22, 22),
)


def main():
    base = Path(os.environ["OUT"])
    jars = [
        base / f"pulse-{name}.jar" for name in ("Panel", "Reader", "Analysis", "Policy")
    ]
    cp = os.pathsep.join(
        map(str, [*jars, base / "trial.jar", os.environ["SDK"], os.environ["FASTJSON"]])
    )
    trials = []
    for seq in WINDOWS + HOLDOUT:
        result = subprocess.run(
            ["java", "-cp", cp, "trial.Trial"],
            input=",".join(map(str, seq)) + "\n",
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        frame, *values = result.stdout.splitlines()
        if len(values) != 3:
            raise ValueError("invalid panel")
        trials.append(dict(sequence=seq, frame=frame, values=values))
    with (base / "controls.json").open("x") as f:
        json.dump(
            dict(
                artifacts={j.name: sha256(j.read_bytes()).hexdigest() for j in jars},
                trials=trials[: len(WINDOWS)],
                holdout=trials[len(WINDOWS) :],
            ),
            f,
        )


if __name__ == "__main__":
    main()
