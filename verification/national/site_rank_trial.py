"""Isolated counterfactual ranking. Keep the original receipt and prompts replayable."""

from . import site_bus as bus
from .site_dir_review import load
from .site_directory import inputs, work_root
from verification.probes.guard import check


def evidence_packet(packet, report):
    items = []
    for row in packet["items"]:
        paths = [
            {k: v for k, v in path.items() if k != "formulas"}
            for path in bus.uses(report, row, packet["logic"])
        ]
        check(
            {p["consumer"] for p in paths} == set(row["consumers"]),
            "missing consumer path",
        )
        items.append(
            dict(
                {k: v for k, v in row.items() if k not in ("concept", "basis")},
                uses=paths,
            )
        )
    return dict(packet, items=items)


def run(*, replay, variant, expected_invalid=()):
    catalog = load("bus_catalog")
    report = load("build/report")
    req = bus.object_request(inputs(report), catalog)
    selected = bus.select(req, replay=True)
    packet = bus.metric_request(req, catalog, selected)
    stable = evidence_packet(packet, report)
    check(variant in ("rank", "blind", "split"), "unknown ranking mode")
    flags = [
        (work_root() / f"bus_role_{row['id']}.json").exists() for row in req["items"]
    ]
    check(
        all(flags) if variant == "blind" else not any(flags),
        "inconsistent independent evidence",
    )
    if all(flags):
        for row, read in zip(stable["items"], req["items"], strict=True):
            row["blind_role"] = bus.infer_role(read, report, req["logic"], replay=True)
    rows = bus.rank(stable, replay=replay, separate=variant == "split")
    check(
        all(r["decision"] != "hint" or not r["picks"] for r in rows),
        "hint with metrics",
    )
    if expected_invalid:
        from verification.probes.guard import Stopped

        owners = {r["id"]: r["object_index"] for r in packet["items"]}
        rejected = sorted(
            r["id"]
            for r in rows
            if any(
                j not in packet["metrics"].get(owners[r["id"]], {}) for j in r["picks"]
            )
        )
        check(replay and rejected == list(expected_invalid), "unexpected scope control")
        try:
            bus.project(packet, catalog, rows)
        except Stopped as exc:
            check(str(exc) == "metric outside selected object", "unexpected failure")
            return None
        raise ValueError("scope control accepted")
    bus.project(packet, catalog, rows)
    print(
        "validated",
        len(rows),
        sum(r["decision"] == "object" for r in rows),
        sum(bool(r["picks"]) for r in rows),
        flush=True,
    )
    return rows


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("variant", choices=("rank", "blind", "split"))
    run(
        replay=(work_root() / "bus_metrics.json").exists(),
        variant=parser.parse_args().variant,
    )
