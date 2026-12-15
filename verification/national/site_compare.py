"""Paired dky3 review on a frozen GOAS receipt. Each run has a private work directory."""

from pathlib import Path
from time import monotonic
import os
from akg.knowledge import digest
from analyzer.field import encode
from verification.probes.guard import check
from workbench.settings import Settings
from . import site_review as review
from .site_bus import attach

PROFILES = {
    "8015": ("intranet-deepseek-v41-8015", "deepseek-v41"),
    "8016": ("intranet-qwen4-35b-a3b-8016", "Qwen4-35B-A3B"),
}


def profile(port):
    cfg = Settings("dky3-dev", Path("/unused"), Path("/unused"), {})
    key, name = PROFILES[port]
    model = cfg.models[key]
    check(
        model["model"] == name
        and model["available"]
        and model["url"] == f"http://192.168.72.69:{port}/v1",
        "profile mismatch",
    )
    return model


def main(port, replay, *, base=Path("/baseline"), out=Path("/work/review")):
    os.umask(0o077)
    model = profile(port)
    out.mkdir(exist_ok=replay)
    report, trial, snapshot = (
        review.read(base / "build" / (n + ".json"))
        for n in ("report", "trial", "snapshot")
    )
    raw = (base / "build/fixture/states.json").read_bytes()
    receipt = review.read(base / "site.json")
    reference = review.read(base / "reference.json")
    check(
        [digest(x) for x in (report, trial, snapshot, receipt)]
        == [reference[k] for k in ("application", "trial", "observations", "receipt")],
        "paired inputs changed",
    )
    review.logic.replay_source(report, raw, report["package_sha256"])
    request = review.requests(report, receipt["catalog"])
    attach(request, receipt["bus_evidence"])
    verified, ask = review.reviewer(
        digest(report), out, replay, model, output_format=review.response_format
    )

    def timed(name, data, prompt):
        start = monotonic()
        try:
            return ask(name, data, prompt)
        finally:
            info = dict(
                stage=name,
                seconds=round(monotonic() - start, 3),
                input=digest(data),
                model=model["model"],
                accepted=name in verified,
                attempt=verified.get(name, {}).get("attempt"),
            )
            print("timing", info, flush=True)
            if not replay:
                (out / (name + ".timing.json")).write_bytes(encode(info))

    review.evaluate(
        report,
        receipt["catalog"],
        request,
        trial,
        snapshot,
        raw,
        out,
        verified,
        timed,
        model,
    )


def discovery(port, replay, mode, *, base=Path("/baseline")):
    from . import site_bus as bus
    from .site_directory import inputs
    from .site_rank_trial import evidence_packet

    os.umask(0o077)
    report = review.read(base / "build/report.json")
    catalog = review.read(base / "bus_catalog.json")
    ref = review.read(base / "reference.json")
    check(digest(report) == ref["application"], "wrong application")
    req = bus.object_request(inputs(report), catalog)
    if mode == "objects":
        data = req
        tool = "bus_objects"
    else:
        selected = ref["bus"]["bus_objects"]["response"]["items"]
        packet = bus.metric_request(req, catalog, selected)
        if mode in ("one42", "short42"):
            check(replay, "isolated read is a replay control")
            packet["items"] = [r for r in packet["items"] if r["id"] == 42]
            idx = packet["items"][0]["object_index"]
            options = packet["metrics"][idx]
            if mode == "short42":
                options = {k: v for k, v in options.items() if "电量" in v}
            packet["metrics"] = {idx: options}
        data = packet if mode == "classic" else evidence_packet(packet, report)
        if mode == "extended":
            meta = review.read(base / "business-metadata.json")
            check(
                digest(meta)
                == "9ecb2c03b9a8667890ea433eb7d0ceacaeeaaa53ec59f274f646b0a5e448dcc9"
                and meta["snapshot"] == ref["snapshot"],
                "wrong metadata",
            )
            for options in data["metrics"].values():
                for idx, name in options.items():
                    desc = meta["metrics"][catalog["metrics"][idx]["MEAS_ID"]]["DESCR"]
                    if desc != name:
                        options[idx] = name + "（目录说明：" + desc + "）"
        tool = "bus_metrics"
    print("request", mode, digest(data), len(encode(data)), flush=True)
    start = monotonic()
    if mode == "objects":
        rows = bus.select(data, replay=replay, trial_port=port)
    else:
        rows = bus.rank(
            data, replay=replay, separate=mode != "classic", trial_port=port
        )
    print("elapsed", mode, round(monotonic() - start, 3), flush=True)
    if mode == "objects":
        bus.metric_request(req, catalog, rows)
    else:
        check(
            all(r["decision"] != "hint" or not r["picks"] for r in rows),
            "hint with metrics",
        )
        bus.project(packet, catalog, rows)
    print("verified", tool, len(rows), flush=True)


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("port", choices=PROFILES)
    p.add_argument(
        "mode",
        choices=["review", "objects", "classic", "split", "extended"],
        default="review",
        nargs="?",
    )
    p.add_argument("--replay", action="store_true")
    args = p.parse_args()
    if args.mode == "review":
        main(args.port, args.replay)
    else:
        discovery(args.port, args.replay, args.mode)
