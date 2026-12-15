"""Collect only business object types, metric definitions and service declarations."""

from collections import Counter
import os
from akg.knowledge import digest
from analyzer.field import encode
from verification.probes.guard import check
from .site_directory import ROOT


def definitions(get, kind, columns):
    rows = []
    count = None
    for page in range(1, 33):
        result = get("search_national_directory", kind=kind, page_index=page, limit=100)
        if count is None:
            count = result["reported_count"]
        check(result["reported_count"] == count, "directory count changed")
        rows.extend({key: row[key] for key in columns} for row in result["rows"])
        if result["next_page"] is None:
            check(len(rows) == count and count > 0, "incomplete definitions")
            return rows
        check(result["next_page"] == page + 1, "directory page gap")
    raise ValueError("directory budget exceeded")


def collect(get):
    bus = get("discover_national_bus")
    routes = get("discover_national_measurements")
    check(bus["source_fingerprint"] == routes["source_fingerprint"], "mixed sources")
    types = definitions(get, "types", ("CODE", "NAME_CHN"))
    metrics = definitions(
        get, "metrics", ("OBJ_ID", "MEAS_ID", "NAME_CHN", "measurement_method")
    )
    check(len({x["CODE"] for x in types}) == len(types), "ambiguous object code")
    codes = {t["CODE"] for t in types}
    check(all(m["OBJ_ID"] in codes for m in metrics), "unknown metric owner")
    check(
        len({(m["OBJ_ID"], m["MEAS_ID"]) for m in metrics}) == len(metrics),
        "duplicate scoped metric",
    )
    methods = {k: dict(service=v["service"]) for k, v in routes["methods"].items()}
    return dict(
        types=types,
        metrics=metrics,
        methods=methods,
        source=digest(bus["source_fingerprint"]),
        map_version=bus["business_map"]["version"],
    )


def main():
    from .site_gateway import get

    os.umask(0o077)
    data = collect(get)
    with (ROOT / "bus_catalog.json").open("xb") as f:
        f.write(encode(data))
    counts = Counter(m["OBJ_ID"] for m in data["metrics"])
    codes = {t["CODE"] for t in data["types"]}
    print(
        len(codes),
        len(data["metrics"]),
        len(counts),
        sum(n for k, n in counts.items() if k not in codes),
        max(counts.values()),
        digest(data)[:12],
    )


if __name__ == "__main__":
    main()
