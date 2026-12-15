"""Inspect synthetic P10 JSON artifacts and an exported GOAS ZIP, without executing it."""

from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from akg.knowledge import digest
from workbench.bus_contract import gaps


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def check_samples(root):
    name = "acline-dev-measure-synthetic-v1"
    path = root / "descriptors" / (name + ".json")
    op = json.loads(path.read_bytes())
    fp = op.pop("descriptor_sha256")
    require(digest(op) == fp, "operation digest mismatch")
    require(
        op["maturity"] == "synthetic"
        and op["read_only"] is True
        and op["source_service"] == "dcloud.bigdata.measure.DevMeasureHis"
        and op["source_method"] == "AclineDevMeasure"
        and op["wire_suffix"] == ":::AclineDevMeasure",
        "expected synthetic read descriptor",
    )
    fixtures = root / "fixtures" / name

    def load(filename):
        return json.loads((fixtures / (filename + ".json")).read_bytes())

    samples = [
        load("success-measure"),
        load("source-exception"),
        *load("edge-cases")["cases"].values(),
    ]
    states = set()
    for case in samples:
        require(
            (
                case["operation_id"],
                case["operation_revision"],
                case["descriptor_sha256"],
            )
            == (op["operation_id"], op["revision"], fp),
            "fixture revision mismatch",
        )
        p = case["params"]
        wire = case["expected_wire_request"]
        params = dict(
            ids=[dict(sgDevId=p["sg_dev_id"])],
            measType=p["meas_type"],
            dataSourceId=p["data_source_id"],
            startTime=p["start_time_ms"],
            endTime=p["end_time_ms"],
            interval=p["interval"],
            dataType=p["data_type"],
            timeSpace=p["time_space"],
        )
        require(
            set(p) == set(op["request_schema"]["required"])
            and wire["method"] == op["source_method"]
            and wire["service"] == op["source_service"]
            and digest(wire["params"]) == digest(params)
            and wire["encoded"].endswith(op["wire_suffix"])
            and digest(json.loads(wire["encoded"].removesuffix(op["wire_suffix"])))
            == digest(params),
            "wire request mismatch",
        )
        source = case["mock_source_response"]
        if "expected_error" in case:
            states.add(case["expected_error"]["category"])
            continue
        response = case["expected_response"]
        signals = source["completeness_signals"]
        done = signals.get("completeness_hint") == "complete"
        partial = any(
            signals.get(k) is True for k in ("truncated", "has_more", "shard_failed")
        )
        status = "unknown" if done == partial else ("complete" if done else "partial")
        require(
            response["completeness"] == status
            and digest(source["payload"]) == digest(response["payload"]),
            "completeness or raw payload changed",
        )
        states.add(status)
    require(
        {"complete", "partial", "unknown", "source_exception", "unsupported_type"}
        <= states,
        "incomplete synthetic coverage",
    )
    return dict(op, descriptor_sha256=fp), len(samples)


def main():
    root, archive = map(Path, sys.argv[1:])
    op, count = check_samples(root)
    with ZipFile(archive) as z:
        doc = json.loads(z.read("contract.json"))
        for file, field in (
            ("BusinessProgram.java", "source_sha256"),
            ("Selected.java", "adapter_sha256"),
        ):
            require(
                sha256(z.read(file)).hexdigest() == doc["program"][field],
                "source changed",
            )
    print(
        json.dumps(
            dict(
                tool_revision=doc["revision"],
                operation=op["operation_id"],
                revision=op["revision"],
                descriptor_sha256=op["descriptor_sha256"],
                checked_fixtures=count,
                required_params=op["request_schema"]["required"],
                inputs=gaps(doc, op),
                binding_ready=False,
                production_authorized=False,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
