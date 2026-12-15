"""Read-only Logic IR and version impact for bounded field discovery reports."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from workbench.impact import compare
from workbench.claims import assessment
from workbench.recovery import project, knowledge, walk
from .review import packet
from .receive import HEX, METHOD, unpack
from .discover import identify
from .returns import parameters
from .queries import OPERATORS
from .pipelines import verify_report
from . import states, ordered_rows


def require(value):
    if not value:
        raise ValueError("inconsistent discovery evidence")


def validate(report):
    """Check the cross-references used by the projector. A hash does not prove provenance."""
    ref = packet(report)["report"]
    if "returns" not in report:
        raise ValueError("logic evidence required, scan with --logic or --query-policy")
    require(report["coverage"] == "explicit_static_only")
    units, calls = report["units"], report["calls"]
    require(0 < len(units) <= 4096)
    entries = {u["entry"] for u in units}
    require(len(entries) == len(units))
    for entry in entries:
        require(METHOD.fullmatch(entry))
    for item in report["artifacts"]:
        require(HEX.fullmatch(item["sha256"]))
    for item in report["classes"].values():
        require(
            HEX.fullmatch(item["sha256"])
            and type(item["artifact"]) is int
            and 0 <= item["artifact"] < len(report["artifacts"])
        )
    for c in calls:
        require(
            METHOD.fullmatch(c["caller"])
            and METHOD.fullmatch(c["callee"])
            and type(c["offset"]) is int
            and 0 <= c["offset"] <= 65535
        )
    for method, item in report["returns"].items():
        require(METHOD.fullmatch(method))
        if "root" not in item:
            require(isinstance(item.get("gap"), str))
            continue
        for _, node in walk(item["root"]):
            if "site" in node:
                i = node["site"]
                require(type(i) is int and 0 <= i < len(calls))
                require(
                    calls[i]["caller"] == method
                    and calls[i]["callee"] == node["callee"]
                    and calls[i]["offset"] == node["offset"]
                )
            if "unit" in node:
                j = node["unit"]
                require(
                    type(j) is int
                    and 0 <= j < len(units)
                    and units[j]["entry"] == node["callee"]
                )
            if node["op"] == "parameter":
                require(
                    type(node["value"]) is int
                    and 0 <= node["value"] < len(parameters(method))
                )
    for u in units:
        require(u["status"] == "needs_review" and u["entry"] in u["logic_methods"])
        require(all(type(i) is int and 0 <= i < len(calls) for i in u["site_ids"]))
        require(len(u["site_ids"]) == len(set(u["site_ids"])))
        for query in u.get("query_paths", []):
            method = u["entry"]
            for i in query["path"]:
                require(
                    type(i) is int
                    and i in u["site_ids"]
                    and calls[i]["caller"] == method
                )
                method = calls[i]["callee"]
            require(
                query["path"]
                and type(query["site"]) is int
                and query["site"] == query["path"][-1]
                and method in report["query"]["ports"]
            )
            if "table" in query:
                require(len(query["predicates"]) == len(parameters(method)) - 1)
                for n, p in enumerate(query["predicates"], 1):
                    value = p["parameter"]
                    require(
                        type(p["bind"]) is int
                        and p["bind"] == n
                        and p["op"] in OPERATORS.values()
                    )
                    require(
                        (
                            type(value) is int
                            and 0 <= value < len(parameters(u["entry"]))
                        )
                        or (value is None and query.get("gap") == "unknown_parameter")
                    )
            else:
                require("gap" in query)
    verify_report(report)
    states.verify_report(report)
    ordered_rows.verify_report(report)
    return ref


def replay_source(report, package, checksum):
    if package is None or not checksum:
        raise ValueError("supply both package and independent SHA-256")
    snapshot = unpack(package, checksum)
    restored = identify(snapshot, report["anchors"], report["external"])
    restored["package_sha256"] = sha256(package).hexdigest()
    if packet(restored)["report"] != packet(report)["report"]:
        raise ValueError("discovery report differs from the supplied field package")
    return restored["package_sha256"]


def derive(report, package=None, checksum=None):
    # Static replay and cross-package screening do not need the workbench's
    # runtime observation readers or any selected implementation template.
    from workbench.scan import view_for

    ref = validate(report)
    if package is not None or checksum is not None:
        replay_source(report, package, checksum)
    units = []
    for u in report["units"]:
        view = view_for(report, u, ref, {}, dict(evidence=[]))
        ir = project(report, u, ref, view)
        units.append(
            dict(
                logic=ir,
                card=knowledge(ir),
                checks=assessment(ir, view, replayed=checksum),
            )
        )
    return dict(
        schema="akg.discovered-logic/1",
        report=ref,
        executable=False,
        source_check="replayed" if package is not None else "report_only",
        scope=dict(
            application=report["artifacts"][0]["name"],
            anchors=sorted(report["anchors"]),
            external=sorted(report["external"]),
            policy=report.get("query", {}).get("policy"),
            collections=report.get("collection_schema"),
            functions=report.get("functions", {}).get("schema"),
            **({"states": report["states"]} if "states" in report else {}),
        ),
        units=units,
    )


def read(path, package=None, checksum=None):
    with path.open("rb") as stream:
        data = stream.read((64 << 20) + 1)
    if len(data) > 64 << 20:
        raise ValueError("discovery report exceeds 64 MiB")
    payload = None
    if package is not None:
        with package.open("rb") as stream:
            payload = stream.read((64 << 20) + 1)
    return derive(json.loads(data), payload, checksum)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--against", type=Path)
    parser.add_argument("--package", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--after-package", type=Path)
    parser.add_argument("--after-sha256")
    args = parser.parse_args()
    try:
        if not args.against and (args.after_package or args.after_sha256):
            parser.error("second package requires --against")
        result = read(args.report, args.package, args.sha256)
        if args.against:
            result = compare(
                result, read(args.against, args.after_package, args.after_sha256)
            )
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
    except (
        ValueError,
        OSError,
        TypeError,
        IndexError,
        AttributeError,
        KeyError,
        RecursionError,
    ) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
