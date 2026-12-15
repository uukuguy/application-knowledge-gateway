"""Compare two validated field packages with a release's offline route declarations."""

import argparse
import json
import logging
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer.receive import unpack
from .release import installed
from .bus_readback import declaration, require, Unverified

OWNERS = {"dcloud/bigdata/measure/" + x for x in ("DevMeasureHis", "ConMeasureHis")}


def offline_routes():
    _, files = installed("data-gateway", "1.1.0")
    code = {
        p: v for p, v in files.items() if p.startswith("epri_national_dispatch_bus/")
    }
    require(code, "missing_provider")

    from epri_national_dispatch_bus.measurements import NationalMeasurements

    def disconnected(*args, **kwargs):
        raise Unverified("source_forbidden")

    with TemporaryDirectory() as temp:
        routes = NationalMeasurements(disconnected, temp, "offline-release").discover()
    return routes, digest(["1.1.0", code, routes["methods"]])


def compare(application, sdk, discovery):
    _, classes, _, sites, gaps = application[:5]
    artifacts, declarations, methods, _, sdk_gaps = sdk[:5]
    calls = {}
    for site in sites:
        owner, method = site["callee"].split(".", 1)
        if owner in OWNERS and not method.startswith("<"):
            calls.setdefault(site["callee"], []).append(
                dict(caller=site["caller"], offset=site["offset"])
            )
    require(calls, "no_measurement_calls")
    rows = []
    for anchor, offsets in sorted(calls.items()):
        owner, method = anchor.split(".", 1)
        name = method.split(":", 1)[0]
        flags = methods.get(anchor, [])
        exact = "public" in flags and "static" not in flags and "private" not in flags
        declared = discovery["methods"].get(name)
        matching_route = bool(
            declared and declared["service"] == owner.replace("/", ".")
        )
        checkable = bool(declaration(anchor, discovery))
        sdk_class = declarations.get(owner)
        visible = owner not in classes or (
            sdk_class and classes[owner]["sha256"] == sdk_class["sha256"]
        )
        limitations = []
        if not exact:
            limitations.append("missing_sdk_signature")
        if not visible or any(
            g["kind"] == "duplicate_class" and g["owner"] == owner for g in gaps
        ):
            limitations.append("application_sdk_conflict")
        if not matching_route:
            limitations.append("no_service_method")
        elif not checkable:
            limitations.append("unsupported_readback_contract")
        if sdk_gaps:
            limitations.append("incomplete_sdk_scan")
        rows.append(
            dict(
                anchor=anchor,
                sites=offsets,
                sdk_declaration=exact,
                abstract="abstract" in flags,
                sdk_artifact=artifacts[sdk_class["artifact"]]["sha256"]
                if sdk_class
                else None,
                service_method=matching_route,
                readback_supported=not limitations,
                gaps=limitations,
            )
        )
    return dict(rows=rows, application_gaps=len(gaps), sdk_gaps=len(sdk_gaps))


def load(path, expected):
    with path.open("rb") as fp:
        return unpack(fp.read((64 << 20) + 1), expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("package", "sdk-package"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("sha", "sdk-sha"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument(
        "--sdk-origin",
        choices=("epri_local", "site_candidate", "synthetic"),
        required=True,
    )
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        routes, release = offline_routes()
        result = compare(
            load(args.package, args.sha), load(args.sdk_package, args.sdk_sha), routes
        )
        print(
            json.dumps(
                dict(
                    schema="akg.bus-anchor-review/1",
                    application=args.sha,
                    sdk=args.sdk_sha,
                    sdk_origin=args.sdk_origin,
                    release=release,
                    **result,
                    source_called=False,
                    production_verified=False,
                    executable=False,
                ),
                sort_keys=True,
            )
        )
    except Exception as exc:
        print(
            "Anchor review stopped",
            str(exc) if isinstance(exc, Unverified) else "invalid_package_or_release",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
