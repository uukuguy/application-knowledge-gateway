"""Capture only directory metadata on the trial host. Never execute a data query."""

from datetime import datetime, timezone
from pathlib import Path
import json
import os

from akg.knowledge import digest
from verification.probes.guard import check
from .site_bus_catalog import collect

TOOLS = (
    "discover_national_bus",
    "search_national_directory",
    "discover_national_measurements",
    "prepare_national_measurement_query",
    "fetch_national_measurements",
    "get_national_measurement_query",
    "read_national_measurements",
)


def capture(get, req):
    start = datetime.now(timezone.utc).isoformat()
    tools = {t["name"]: t for t in req("tools/list", {})["tools"] if t["name"] in TOOLS}
    check(set(tools) == set(TOOLS), "missing contract")
    contracts = {
        k: {f: t[f] for f in ("inputSchema", "outputSchema")} for k, t in tools.items()
    }
    pages = []

    def logged(name, **params):
        if name == "search_national_directory":
            check(
                params["kind"] in ("types", "metrics")
                and set(params) == {"kind", "page_index", "limit"},
                "unexpected directory query",
            )
        else:
            check(
                name in ("discover_national_bus", "discover_national_measurements")
                and not params,
                "discovery only",
            )
        data = get(name, **params)
        if name == "search_national_directory":
            pages.append(
                dict(
                    kind=params["kind"],
                    page=params["page_index"],
                    count=len(data["rows"]),
                    total=data["reported_count"],
                    consistent=data.get("transaction_snapshot_verified") is True,
                )
            )
        return data

    catalog = collect(logged)
    meta = logged("discover_national_measurements")
    check(digest(meta["source_fingerprint"]) == catalog["source"], "source changed")
    rules = {
        k: meta[k]
        for k in (
            "data_type",
            "sample_minutes",
            "numeric_flag",
            "business_quality",
            "unit_basis",
            "time_axis",
            "query_interval",
            "maximum_objects",
            "maximum_points_per_source_shard",
            "metric_defaults_version",
        )
    }
    return dict(
        start=start,
        end=datetime.now(timezone.utc).isoformat(),
        catalog=catalog,
        pages=pages,
        rules=rules,
        contracts=contracts,
    )


def main():
    from .site_gateway import get, req

    os.umask(0o077)
    snapshot = capture(get, req)
    with Path("/work/capture.json").open("x") as f:
        json.dump(snapshot, f, ensure_ascii=False)
    print(
        "directory",
        digest(snapshot["catalog"])[:12],
        "contracts",
        digest(snapshot["contracts"])[:12],
        "pages",
        len(snapshot["pages"]),
    )


if __name__ == "__main__":
    main()
