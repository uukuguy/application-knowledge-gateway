"""Offline-only reduction on the trial host. Export no SDK, device, value or site config."""

from pathlib import Path
import json
import os
import re
from akg.knowledge import digest
from analyzer.field import encode
from verification.probes.guard import check
from .goas_rows import project

ROOT = Path("/work")
BASE = Path("/baseline")


def read(path):
    return json.loads(path.read_bytes())


def write(name, data):
    with (ROOT / name).open("xb") as f:
        f.write(encode(data))


def public_schema(value):
    if isinstance(value, dict):
        return {
            k: public_schema(v)
            for k, v in value.items()
            if k not in {"description", "examples", "example", "default"}
        }
    if isinstance(value, list):
        return [public_schema(x) for x in value]
    return value


def portable_catalog(catalog):
    codes = {r["CODE"]: f"T{i:04d}" for i, r in enumerate(catalog["types"], 1)}
    check(len(codes) == len(catalog["types"]), "duplicate type")
    types = [
        dict(CODE=codes[r["CODE"]], NAME_CHN=r["NAME_CHN"]) for r in catalog["types"]
    ]
    metrics = [
        dict(
            OBJ_ID=codes[r["OBJ_ID"]],
            MEAS_ID=f"M{i:05d}",
            NAME_CHN=r["NAME_CHN"],
            measurement_method=r["measurement_method"],
        )
        for i, r in enumerate(catalog["metrics"], 1)
    ]
    methods = {k: dict(service=v["service"]) for k, v in catalog["methods"].items()}
    return dict(
        types=types,
        metrics=metrics,
        methods=methods,
        source=digest([types, metrics, methods]),
        map_version=catalog["map_version"],
    )


def prepare():
    capture = read(ROOT / "capture.json")
    cat = capture["catalog"]
    check(
        cat == read(BASE / "bus_catalog.json"),
        "directory drift, recapture or rebuild baseline",
    )
    safe = portable_catalog(cat)
    write("bus_catalog.json", safe)
    for name, sha in read(BASE / "site.json")["bus_audits"].items():
        check(
            re.fullmatch(r"bus_(?:objects|metrics|(?:check|decide|role)_\d+)", name),
            "unexpected audit",
        )
        audit = read(BASE / (name + ".json"))
        check(digest(audit) == sha, "changed audit")
        write(name + ".json", audit)
    anchors = read(BASE / "independent/anchors.json")
    methods = [
        {k: r[k] for k in ("anchor", "sdk_declaration", "service_method", "abstract")}
        for r in anchors["rows"]
    ]
    check(all(r["sdk_declaration"] for r in methods), "missing SDK declaration")
    # The control exposes only the GOAS guard projection. Never include original point values.
    window = project(read(Path("/window/read.json")))
    check(window == ["G1,,unknown"] * 10, "unexpected quality control")
    write(
        "metadata.json",
        dict(
            start=capture["start"],
            end=capture["end"],
            pages=capture["pages"],
            rules=capture["rules"],
            contracts=public_schema(capture["contracts"]),
            anchors=methods,
            control=dict(
                scenario="quality-unknown",
                rows=window,
                unit=None,
                interval_seconds=60,
                values_available=False,
            ),
        ),
    )


def scoped():
    from .site_gateway import get
    from .site_bus_catalog import collect

    catalog = read(ROOT / "capture.json")["catalog"]
    check(catalog == collect(get), "directory drift")
    rows = []
    for obj in read(BASE / "site.json")["catalog"]["object_types"]:
        code = obj["object_type"].removeprefix("bus_")
        ordinal = next(i for i, r in enumerate(catalog["types"]) if r["CODE"] == code)
        for kind, key in (("types", "CODE"), ("metrics", "OBJ_ID")):
            expected = [x for x in catalog[kind] if x[key] == code]
            samples = []
            for page in range(1, 33):
                data = get(
                    "search_national_directory",
                    kind=kind,
                    object_code=code,
                    page_index=page,
                    limit=100,
                )
                samples.extend(
                    {k: v[k] for k in catalog[kind][0]} for v in data["rows"]
                )
                if data["next_page"] is None:
                    break
                check(data["next_page"] == page + 1, "page gap")
            check(
                samples == expected
                and len(samples) == data["reported_count"]
                and data["next_page"] is None,
                "scope mismatch",
            )
            rows.append(
                dict(
                    kind=kind,
                    ordinal=ordinal,
                    count=len(samples),
                    same_order=True,
                    same_set=True,
                )
            )
    write("queries.json", rows)


def export():
    from contextlib import closing
    import sqlite3
    from workbench.graph import stored_graph
    from .site_verify import main as verify

    verify()
    out = ROOT / "independent"
    receipt = read(ROOT / "site.json")
    catalog = read(ROOT / "bus_catalog.json")
    check(
        catalog == portable_catalog(read(ROOT / "capture.json")["catalog"]),
        "projection mismatch",
    )
    metadata = read(ROOT / "metadata.json")
    metadata["queries"] = read(ROOT / "queries.json")
    packet = dict(format="bus-snapshot/1", catalog=catalog, metadata=metadata)
    names = ("static", "supplement", "pairs", "boundaries", "adjudication")
    passes = {k: read(out / (k + ".json")) for k in names}
    bus = {}
    for k in receipt["bus_audits"]:
        check(
            re.fullmatch(r"bus_(?:objects|metrics|(?:check|decide|role)_\d+)", k),
            "unexpected key",
        )
        bus[k] = read(ROOT / (k + ".json"))
    for a in [*passes.values(), *bus.values()]:
        check(
            set(a)
            <= {"model", "profile", "request", "response", "response_sha", "attempt"}
            and a["model"] == "deepseek-v41"
            and a["profile"] == passes["static"]["profile"]
            and digest(a["response"]) == a["response_sha"],
            "invalid audit",
        )
    with closing(
        sqlite3.connect((out / "stage/drafts.sqlite3").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.row_factory = sqlite3.Row
        graph = digest(stored_graph(db))

    def revision(name):
        return digest(read(ROOT / "build" / (name + ".json")))

    ref = dict(
        format="goas-reference/1",
        snapshot=digest(packet),
        application=revision("report"),
        trial=revision("trial"),
        observations=revision("snapshot"),
        receipt=digest(receipt),
        bus=bus,
        passes=passes,
        graph=graph,
    )
    for data in (packet, ref):
        check(
            not re.search(
                r"https?://|(?:\d{1,3}\.){3}\d{1,3}|/Users/|/data/|Bearer |password|api_key|secret|(?<!\w)\d{11,}(?!\w)",
                encode(data).decode(),
                re.I,
            ),
            "export requires inspection",
        )
    write("snapshot.json", packet)
    write("reference.json", ref)
    print("export", digest(packet), digest(ref))


if __name__ == "__main__":
    import argparse

    os.umask(0o077)
    actions = {"prepare": prepare, "scoped": scoped, "export": export}
    parser = argparse.ArgumentParser()
    parser.add_argument("action", nargs="?", choices=actions, default="prepare")
    actions[parser.parse_args().action]()
