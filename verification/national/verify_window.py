"""Run only beside the scoped gateway receipt. Export counts and public metadata."""

from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path
import json


def verify(lines):
    payload = json.loads(Path("/state/pulse-trial/read.json").read_text())
    state = payload["state"]
    values = [
        int(
            (Decimal(str(row["source_metadata"]["raw_value"])) * 100).to_integral_value(
                rounding=ROUND_HALF_EVEN
            )
        )
        for row in payload["rows"]
    ]
    delta = values[-1] - values[0]
    span = max(values) - min(values)
    label = "WIDE" if span >= 500 else "SHIFT" if abs(delta) > 100 else "QUIET"
    if lines != [str(delta), str(span), label]:
        raise ValueError("independent replay mismatch")
    print(
        json.dumps(
            dict(
                catalog=payload["catalog"],
                points=len(values),
                source_calls=state["source_calls"],
                quality=state["business_quality"],
                unit=state["unit"],
                matched=len(lines),
            )
        )
    )
