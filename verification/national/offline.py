"""Rebuild an isolated GOAS draft from a portable catalog and pinned reviews."""

from contextlib import closing
from hashlib import sha256
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile

from akg.knowledge import digest
from analyzer import logic
from analyzer.field import encode
from verification.probes.guard import check
from workbench.graph import stored_graph
from . import site_bus, site_review
from .site_bus_catalog import collect
from .site_directory import offline_root
from .site_review import read


def directory(sim, packet, extra=None):
    cat = collect(sim.get)
    cat["source"] = digest([cat["types"], cat["metrics"], cat["methods"]])
    check(cat == packet["catalog"], "directory drift")
    meta = packet["metadata"]
    queries = meta["queries"]
    check(
        queries and all(q["same_set"] and q["same_order"] for q in queries),
        "invalid controls",
    )
    for q in queries:
        code = cat["types"][q["ordinal"]]["CODE"]
        kind = q["kind"]
        key = "CODE" if kind == "types" else "OBJ_ID"
        rows = []
        for page in range(1, 33):
            result = sim.get(
                "search_national_directory",
                kind=kind,
                object_code=code,
                page_index=page,
                limit=100,
            )
            rows.extend({k: r[k] for k in cat[kind][0]} for r in result["rows"])
            if result["next_page"] is None:
                break
        check(
            result["next_page"] is None
            and len(rows) == q["count"] == result["reported_count"]
            and rows == [r for r in cat[kind] if r[key] == code],
            "scope drift",
        )
    check(
        sim.replay("quality-unknown") == dict(meta["control"], offline=True)
        and meta["control"]["rows"] == ["G1,,unknown"] * 10,
        "quality drift",
    )
    check(
        all(sim.contract(k) == v for k, v in meta["contracts"].items()), "schema drift"
    )
    print(
        "objects",
        len(cat["types"]),
        "metrics",
        len(cat["metrics"]),
        "scopes",
        len(queries),
    )
    if extra:
        for kind, key in (("types", "CODE"), ("metrics", "MEAS_ID")):
            rows = []
            for page in range(1, 33):
                result = sim.get(
                    "search_national_directory", kind=kind, page_index=page, limit=100
                )
                rows.extend(result["rows"])
                if result["next_page"] is None:
                    break
            expected = [dict(r, **extra[kind][r[key]]) for r in cat[kind]]
            control = extra["checks"][kind]
            check(
                rows == expected
                and control["count"] == len(rows)
                and control["same_order"]
                and control["same_set"],
                "extended directory drift",
            )
        check(
            all(sim.contract(k) == v for k, v in extra["contracts"].items()),
            "contract drift",
        )
        for tool, section in (
            ("discover_national_bus", "bus"),
            ("discover_national_measurements", "measurement"),
        ):
            data = sim.get(tool)
            check(
                all(data[k] == v for k, v in extra[section].items()), "metadata drift"
            )
        check(
            all(sim.model(alias) == model for alias, model in extra["models"].items()),
            "model mismatch",
        )
        linked = [
            (r["OBJ_ID"], extra["metrics"][r["MEAS_ID"]]["TABLE_ALIAS"])
            for r in cat["metrics"]
        ]
        print(
            "declared model references",
            sum(bool(alias) for _, alias in linked),
            "distinct object codes",
            sum(
                1
                for owner, alias in linked
                if alias and extra["models"][alias]["object_code"] != owner
            ),
        )
        print(
            "models",
            len(extra["models"]),
            "fields",
            sum(len(v["fields"]) for v in extra["models"].values()),
        )
        print(
            "metadata",
            sim.metadata_sha[:12],
            "contracts",
            len(extra["contracts"]),
            "categories",
            len({r["CATEGORY"] for r in extra["types"].values()}),
            "metric groups",
            len({r["MEAS_GROUP"] for r in extra["metrics"].values()}),
        )
    return cat


def run(root, *, completeness=False):
    from service_bus_simulator import build, Simulator

    sums = {}
    for line in (root / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split()
        check(
            name in ("snapshot.json", "reference.json")
            and name not in sums
            and sha256((root / name).read_bytes()).hexdigest() == sha,
            "invalid checksum",
        )
        sums[name] = sha
    ref = read(root / "reference.json")
    check(
        len(sums) == 2
        and ref["format"] == "goas-reference/1"
        and ref["snapshot"] == sums["snapshot.json"],
        "mixed reference",
    )
    if (root / "stability.json").is_file():
        from .stability import compare

        compare(read(root / "stability.json"), ref)
    fixture = root / "goas"
    report, trial, obs = (
        read(fixture / (k + ".json")) for k in ("report", "trial", "snapshot")
    )
    check(
        [digest(x) for x in (report, trial, obs)]
        == [ref[k] for k in ("application", "trial", "observations")],
        "fixture changed",
    )
    raw = (fixture / "scan.json").read_bytes()
    logic.replay_source(report, raw, report["package_sha256"])
    work = Path(tempfile.mkdtemp(prefix="replay-", dir=root))
    print("isolated", work)
    db = work / "catalog.sqlite3"
    extras = {}
    extra = None
    meta = root / "business-metadata.json"
    if meta.exists():
        pins = [
            s.split()[0]
            for s in (root / "LOCAL_SHA256SUMS").read_text().splitlines()
            if s.split()[1:] == [meta.name]
        ]
        check(
            len(pins) == 1 and sha256(meta.read_bytes()).hexdigest() == pins[0],
            "metadata checksum",
        )
        extras = dict(metadata=meta, metadata_sha=pins[0])
        extra = read(meta)
    build(root / "snapshot.json", db, ref["snapshot"], **extras)
    sim = (
        Simulator(db, ref["snapshot"], extras["metadata_sha"])
        if extras
        else Simulator(db, ref["snapshot"])
    )
    cat = directory(sim, read(root / "snapshot.json"), extra)
    (work / "build").mkdir()
    (work / "build/report.json").write_bytes(encode(report))
    (work / "bus_catalog.json").write_bytes(encode(cat))
    for k, a in ref["bus"].items():
        check(
            re.fullmatch(r"bus_(?:objects|metrics|(?:check|decide|role)_\d+)", k),
            "invalid key",
        )
        (work / (k + ".json")).write_bytes(encode(a))
    token = offline_root.set(work)
    try:
        receipt = site_bus.build_receipt(replay=True)
    finally:
        offline_root.reset(token)
    check(
        digest(receipt) == ref["receipt"] and receipt["observation"] is None,
        "evidence drift",
    )
    (work / "site.json").write_bytes(encode(receipt))
    request = site_review.requests(report, receipt["catalog"])
    site_bus.attach(request, receipt["bus_evidence"])
    out = work / "independent"
    out.mkdir()
    passes = ref["passes"]
    check(
        set(passes) == {"static", "supplement", "pairs", "boundaries", "adjudication"},
        "missing pass",
    )
    for k, a in passes.items():
        (out / (k + ".json")).write_bytes(encode(a))
    model = dict(model="deepseek-v41", profile_revision=passes["static"]["profile"])
    verified, ask = site_review.reviewer(
        digest(report), out, True, model, output_format=site_review.response_format
    )
    site_review.evaluate(
        report, receipt["catalog"], request, trial, obs, raw, out, verified, ask, model
    )
    path = out / "stage/drafts.sqlite3"
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        graph = digest(stored_graph(conn))
    check(graph == ref["graph"], "graph drift")
    if (root / "ranking.json").is_file():
        from .stability import compare_rankings

        compare_rankings(root, work, ref)
    if (root / "model-comparison.json").exists() or (
        root / "model-checks.json"
    ).exists():
        from .offline_compare import replay_models

        replay_models(root, work, ref)
    if completeness:
        from verification.probes.ir_completeness import main as assess

        assess(root, work)
    print("offline verified", len(ref["bus"]), len(verified), "graph", graph)


def block_network(event, args):
    if event.startswith("socket."):
        raise RuntimeError("network disabled for replay")


if __name__ == "__main__":
    os.umask(0o077)
    sys.addaudithook(block_network)
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--completeness", action="store_true")
    args = parser.parse_args()
    run(args.root.resolve(), completeness=args.completeness)
