"""On-site, offline check of one authorized backend read. Standard library only, no network."""

import argparse
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys

DESCRIPTOR = (
    ":(Ldcloud/bigdata/measure/MeasDataRequest;)Lcom/alibaba/fastjson/JSONObject;"
)
SERVICE = "dcloud.bigdata.measure.DevMeasureHis"
# Only these two operations have a potential counterpart in the current fixture.
TABLES = {
    "AclineDevMeasure": "SG_DEV_ACLINE_B",
    "GeneratorDevMeasure": "SG_DEV_GENERATOR_B",
}
LIMIT = 2 * 1024 * 1024


class Unverified(ValueError):
    """A fixed reason code, never a provider message."""


def require(ok, code):
    if not ok:
        raise Unverified(code)


def unique(items):
    result = dict(items)
    require(len(items) == len(result), "duplicate_key")
    return result


def decode(text):
    def nonfinite(_):
        raise Unverified("nonfinite_json")

    return json.loads(text, object_pairs_hook=unique, parse_constant=nonfinite)


def same(a, b):
    # Equality of raw flags and parameters must not let True stand in for 1.
    def encode(item):
        return json.dumps(item, sort_keys=True, allow_nan=False, separators=(",", ":"))

    return encode(a) == encode(b)


def signature(method):
    return SERVICE.replace(".", "/") + "." + method + DESCRIPTOR


def declaration(anchor, discovery):
    method = next((m for m in TABLES if signature(m) == anchor), None)
    if not method:
        return None
    route = discovery["methods"].get(method)
    if (
        not route
        or route["service"] != SERVICE
        or route.get("model_table") != TABLES[method]
    ):
        return None
    return method


def millis(text):
    stamp = datetime.fromisoformat(text)
    require(
        stamp.utcoffset() is not None and not stamp.microsecond,
        "time_zone_or_precision",
    )
    return int(stamp.timestamp()) * 1000


def bind(bundle):
    require(
        bundle["schema"] == "akg.national-read/1"
        and bundle["scope"] in ("synthetic", "site_candidate"),
        "scope",
    )
    discovery, planned, status, page = (
        bundle[k] for k in ("discovery", "prepared", "status", "page")
    )
    method = declaration(bundle["anchor"], discovery)
    proposal, query = bundle["intent"], status["query"]
    require(
        method and method == proposal["method"] == query["method"], "unmatched_anchor"
    )
    require(
        discovery["query_interval"] == "[start,end)"
        and discovery["data_type"] == "raw_only_0",
        "source_contract",
    )
    origin = bundle["expected_fingerprint"]
    require(
        isinstance(origin, str)
        and origin
        and origin == discovery["source_fingerprint"] == planned["source_fingerprint"],
        "source_changed",
    )
    require(
        planned["job_id"] and planned["job_id"] == status["job_id"] == page["job_id"],
        "job_changed",
    )
    require(
        planned["state"] == "queued"
        and all(
            same(item[k], 1)
            for item, k in (
                (planned, "source_shards"),
                (status, "source_calls"),
                (status, "max_source_calls"),
                (status, "total_shards"),
                (status, "completed_shards"),
                (status, "committed_evidence_pages"),
            )
        ),
        "call_budget",
    )
    require(
        page["partial"] is False
        and page["next_cursor"] is None
        and all(
            v["state"] == "succeeded"
            and v["execution_complete"] is True
            and v["time_axis"] == "source_time_not_collectTime"
            for v in (status, page)
        ),
        "incomplete",
    )
    require(status["transaction_snapshot_verified"] is False, "transaction_scope")
    require(
        len(proposal["object_ids"]) == 1 and isinstance(proposal["object_ids"], list),
        "object_scope",
    )
    obj = proposal["object_ids"][0]
    metric, source = proposal["metric_id"], proposal["data_source_id"]
    require(
        all(
            isinstance(x, str) and re.fullmatch(r"[a-zA-Z0-9_.:-]{1,128}", x)
            for x in (obj, metric, source)
        )
        and source not in {origin, "national-sg", "epri-national-dispatch-bus"},
        "unbound_identity",
    )
    require(
        all(
            proposal[k] == planned[k] == query[k]
            for k in ("object_ids", "metric_id", "data_source_id")
        ),
        "identity_changed",
    )
    definitions = query["metric_definitions"]
    require(
        query["metric_definitions_complete"] is True
        and same(query["metric_definition_count"], 1)
        and planned["metric_definitions"] == definitions
        and len(definitions) == 1
        and definitions[0]["MEAS_ID"] == metric,
        "ambiguous_metric",
    )
    for item in (planned, query, status, page):
        t = item["temporal_semantics"]
        require(
            t["kind"] == "raw_samples"
            and t["aggregation"] == "none"
            and t["hourly_mean_computed"] is False
            and same(t["sample_minutes"], 1)
            and item["unit"] is None
            and item["business_quality"] == "unknown",
            "semantics_changed",
        )
    start, end = (millis(proposal[k]) for k in ("start_time", "end_time"))
    require(
        start % 60000 == end % 60000 == 0
        and 0 < end - start <= 300000
        and same(proposal["sample_minutes"], 1)
        and same(query["sample_minutes"], 1)
        and all(
            millis(p["start_time"]) == start and millis(p["end_time_exclusive"]) == end
            for p in (planned, status)
        ),
        "window_changed",
    )
    expected = dict(
        service=SERVICE,
        method=method,
        params=dict(
            ids=[{"sgDevId": obj}],
            measType=metric,
            dataSourceId=source,
            startTime=start,
            endTime=end,
            dataType=0,
            interval=1,
            timeSpace=1,
        ),
    )
    require(same(bundle["bridge_request"], expected), "bridge_request_changed")
    return dict(object_id=obj, metric_id=metric, data_source_id=source), start, end


def source_rows(response, obj, start, end):
    require(response["success"] is True, "proxy_failure")
    packet = response["body"]
    packet = decode(packet) if isinstance(packet, str) else packet
    require(
        str(packet["code"]) == "200" and isinstance(packet["result"], dict),
        "source_failure",
    )
    rows = {}
    excluded = 0
    require(len(packet["result"]) <= 1, "different_object")
    for key, values in packet["result"].items():
        identity = decode(key)["sgDevId"] if key.startswith("{") else key
        require(identity == obj and isinstance(values, list), "different_object")
        for row in values:
            stamp = row["time"]
            require(
                type(stamp) is int and start <= stamp <= end and stamp % 60000 == 0,
                "unexpected_time",
            )
            if stamp == end:
                excluded += 1
                require(excluded == 1, "duplicate_endpoint")
                continue
            require(stamp not in rows, "duplicate_time")
            rows[stamp] = row
    return rows, excluded


def validity(row):
    # Only numeric presence is specified by this SDK contract. No business quality follows.
    flag, raw = row.get("isNull"), row.get("value")
    require(flag is None or type(flag) is int, "invalid_flag_type")
    require(raw is None or type(raw) in (str, float, int), "invalid_reading_type")
    number = None
    if raw is not None:
        try:
            d = Decimal(str(raw))
            if d.is_finite():
                number = str(d)
        except InvalidOperation:
            pass
    if flag == 1 and number is not None:
        return "valid", number
    return ("invalid" if flag in (0, 1) else "unknown"), number


def readback(bundle):
    identity, start, end = bind(bundle)
    source, excluded = source_rows(
        bundle["bridge_response"], identity["object_id"], start, end
    )
    page = bundle["page"]
    n = (end - start) // 60000
    points = page["points"]
    require(isinstance(points, list) and len(points) == len(source), "lost_rows")
    counts = Counter()
    for point in points:
        meta = point["source_metadata"]
        require(
            decode(point["series"]) == identity
            and all(meta[k] == v for k, v in identity.items()),
            "different_series",
        )
        t = millis(point["time"])
        require(
            t in source
            and same(meta["source_time_ms"], t)
            and meta["logical_time_basis"] == "source_create_time",
            "point_time",
        )
        row = source.pop(t)
        flag, value = validity(row)
        require(
            same(meta["source_flag"], row.get("isNull"))
            and same(meta["raw_value"], row.get("value"))
            and meta["collect_time"] == row.get("collectTime")
            and point["quality"] == flag
            and point["value"] == value
            and point["unit"] == "unknown"
            and meta["business_quality"] == "unknown",
            "point_changed",
        )
        counts[flag] += 1
    full = counts["valid"] == n
    state = (
        "verified_numeric_grid"
        if full
        else "partial_or_unverified"
        if points
        else "empty_unverified"
    )
    for data in (page, bundle["status"]):
        require(
            same(data["point_count"], len(points))
            and same(data["expected_point_count"], n)
            and data["data_coverage"] == ("verified" if full else "unknown")
            and data["data_status"] == state,
            "coverage_changed",
        )
    return dict(
        schema="akg.national-readback/1",
        scope=bundle["scope"],
        anchor=bundle["anchor"],
        expected=n,
        returned=len(points),
        excluded_endpoints=excluded,
        numeric={k: counts[k] for k in ("valid", "invalid", "unknown")},
        coverage=state,
        unit=None,
        business_quality="unknown",
        sdk_signature_verified=False,
        application_path_verified=False,
        production_verified=False,
        executable=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--sha", required=True)
    args = parser.parse_args()
    try:
        # Open only an explicitly selected private handoff, never walk provider data directories.
        p = args.evidence
        require(
            p.is_file()
            and not p.is_symlink()
            and p.stat().st_uid == os.getuid()
            and not p.stat().st_mode & 0o077,
            "private_file_required",
        )
        with p.open("rb") as fp:
            raw = fp.read(LIMIT + 1)
        require(
            len(raw) <= LIMIT and sha256(raw).hexdigest() == args.sha,
            "size_or_checksum",
        )
        print(json.dumps(readback(decode(raw)), sort_keys=True))
    except Exception as exc:
        # Never include raw values or upstream exceptions in logs.
        print(
            "Readback stopped",
            str(exc) if isinstance(exc, Unverified) else "malformed_evidence",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
