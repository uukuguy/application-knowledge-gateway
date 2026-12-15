"""Map a single authorized national window to the existing GOAS quality guard."""

from decimal import Decimal
import json
from pathlib import Path


def project(receipt):
    state, points = receipt["state"], receipt["rows"]
    if not (
        state["state"] == "succeeded"
        and state["point_count"] == len(points) == 10
        and state["source_calls"] == 1
        and state["business_quality"] == "unknown"
        and state["unit"] is None
    ):
        raise ValueError("unverified window or changed business contract")
    first = points[0]["source_metadata"]
    result = []
    for index, point in enumerate(points):
        meta = point["source_metadata"]
        value = Decimal(str(point["value"]))
        if not (
            first["object_id"]
            and first["data_source_id"]
            and meta["object_id"] == first["object_id"]
            and meta["data_source_id"] == first["data_source_id"]
            and meta["metric_id"] == "00002001"
            and meta["source_time_ms"] == first["source_time_ms"] + 60000 * index
            and meta["source_flag"] == 1
            and point["quality"] == "valid"
            and value.is_finite()
            and value == Decimal(str(meta["raw_value"]))
        ):
            raise ValueError("inconsistent measurement")
        # One pseudonym for the single machine. Leave MW absent and propagate
        # unknown business quality. Only GOAS decides the resulting status.
        result.append("G1,," + state["business_quality"])
    return result


if __name__ == "__main__":
    print(
        *project(json.loads(Path("/state/goas-trial/read.json").read_bytes())), sep="\n"
    )
