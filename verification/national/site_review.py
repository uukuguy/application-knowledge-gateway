"""Fresh intranet-only review. No local model, imported audits or fixture answer key."""

from collections import Counter
from datetime import datetime, UTC
import json
import os
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from akg.knowledge import digest
from analyzer import discovery_review as review, logic, operator_boundaries
from analyzer.receive import unpack
from analyzer.field import encode
from verification.probes.bus_anchors import compare
from verification.probes.discovery_run import (
    RULES,
    SUPPLEMENT,
    requests,
    augment,
    pair_request,
    reviewer,
)
from verification.probes.discovery_stage import stage
from verification.probes.guard import check
from workbench.settings import Settings
from .site_schema import response_format
from .site_layers import business_hint

ROOT = Path("/work")
BUILD = ROOT / "build"
OUT = ROOT / "independent"


def read(path):
    return json.loads(path.read_bytes())


def main(*, verify_only=False):
    os.umask(0o077)
    cfg = Settings("dky3-dev", ROOT / "unused", ROOT / "unused", {})
    model = cfg.models[cfg.defaults["llm"]]
    check(
        model["model"] == "deepseek-v41"
        and model["url"] == "http://192.168.72.69:8015/v1"
        and cfg.defaults["gateway"] == "dky3-trial",
        "intranet defaults required",
    )
    report, trial, snapshot = (
        read(BUILD / (name + ".json")) for name in ("report", "trial", "snapshot")
    )
    raw = (BUILD / "fixture/states.json").read_bytes()
    logic.replay_source(report, raw, report["package_sha256"])
    receipt = read(ROOT / "site.json")
    check(
        receipt["gateway"] == cfg.defaults["gateway"]
        and receipt["model"] == model["model"],
        "wrong site",
    )
    if "bus_evidence" in receipt:
        from .site_bus import build_receipt

        check(receipt == build_receipt(), "changed object or metric evidence")
    sdk = (ROOT / "sdk.json").read_bytes()
    comparison = compare(
        unpack(raw, report["package_sha256"]),
        unpack(sdk, sha256(sdk).hexdigest()),
        receipt,
    )
    check(
        len(comparison["rows"]) == 4
        and all(x["sdk_declaration"] for x in comparison["rows"]),
        "SDK signature mismatch",
    )
    catalog = receipt["catalog"]
    request = requests(report, catalog)
    manifest = OUT / "run.json"
    layered = "directory_fit" in receipt.get("directory_audits", {})
    # Keep the original research control replayable with its exact prompt.
    filtered = layered and (
        not manifest.exists() or read(manifest).get("projection") == "object-first"
    )
    if "bus_evidence" in receipt:
        from .site_bus import attach

        attach(request, receipt["bus_evidence"])
    if "directory_evidence" in receipt:
        for row in request["items"]:
            expected = {
                hit["table"]
                for hit in receipt["directory_evidence"]
                if row["id"] in hit["consumers"] and hit["review"] == "candidate"
            }
            check(
                set(row["evidence"]["catalog_terms"]) == expected,
                "unscoped catalog match",
            )
            row["directory_search"] = [
                business_hint(hit)
                if filtered
                else {k: v for k, v in hit.items() if k not in ("consumers", "key")}
                for hit in receipt["directory_evidence"]
                if row["id"] in hit["consumers"]
            ]
    event = receipt["observation"]
    anchors = {
        r["anchor"]
        for r in comparison["rows"]
        if event and r["service_method"] and "." + event["method"] + ":" in r["anchor"]
    }
    bound = [
        i for i, u in enumerate(report["units"]) if anchors.intersection(u["anchors"])
    ]
    check(
        event is None
        or len(anchors) == len(bound) == 1
        and event["source_calls"] == 1
        and event["points"] == 10,
        "unverified observation",
    )
    revision = digest(report)
    run = dict(
        application=revision,
        model=model["model"],
        profile=model["profile_revision"],
        url=model["url"],
        gateway=receipt["gateway"],
        catalog=digest(catalog),
        receipt=digest(receipt),
        trial=digest(trial),
        snapshot=digest(snapshot),
        sdk=sha256(sdk).hexdigest(),
    )
    if filtered:
        run["projection"] = "object-first"
    OUT.mkdir(exist_ok=True)
    passes = ("static", "supplement", "pairs", "boundaries", "adjudication")
    if manifest.exists():
        check(read(manifest) == run, "input changed")
    else:
        check(not any(OUT.iterdir()), "fresh directory required")
        manifest.write_bytes(encode(run))
    (OUT / "anchors.json").write_bytes(encode(comparison))
    prior_passes = {k for k in passes if (OUT / (k + ".json")).is_file()}
    if verify_only:
        check(prior_passes == set(passes), "incomplete review")
    verified, ask = reviewer(
        revision,
        OUT,
        verify_only,
        model,
        OUT,
        reuse_passes=prior_passes,
        output_format=response_format,
    )
    print(
        "site",
        model["url"],
        model["model"],
        "gateway",
        receipt["gateway"],
        "terms",
        list(request["catalog"]),
        "observed",
        bound,
        "resume",
        sorted(prior_passes),
    )

    evaluate(
        report,
        catalog,
        request,
        trial,
        snapshot,
        raw,
        OUT,
        verified,
        ask,
        model,
        event,
        bound,
    )


def evaluate(
    report,
    catalog,
    request,
    trial,
    snapshot,
    raw,
    out,
    verified,
    ask,
    model,
    event=None,
    bound=(),
):
    """Use the same five prompts for a live run and for strict offline replay."""

    def run_pass(name, data, prompt):
        print(
            datetime.now(UTC).isoformat(), name, "start", len(encode(data)), flush=True
        )
        rows = ask(name, data, prompt)
        check(
            verified[name]["model"] == model["model"]
            and verified[name]["profile"] == model["profile_revision"],
            "wrong model",
        )
        return rows

    first = run_pass("static", request, review.PROMPT + RULES)
    enriched = augment(request, first, trial)
    if event:
        enriched["items"][bound[0]]["gateway_observation"] = event
    second = run_pass(
        "supplement",
        enriched,
        review.PROMPT
        + RULES
        + SUPPLEMENT
        + (
            " 目录只来自国调网关。gateway_observation 是唯一实测的入口，功率列未提供，技术有效不能证明业务质量。只说明该入口实际观察到的分支。其他 observations 是合成对照，不得当作现场取数。"
            if event
            else " 目录仅是线索，全部 observations 均为合成对照，无现场观测。"
        ),
    )
    pairs = pair_request(request, second)
    decisions = run_pass(
        "pairs",
        pairs,
        review.PAIR
        + " items 中 left 和 right 引用 units 的 id。只输出 id、decision、basis。",
    )
    prior = run_pass(
        "boundaries", operator_boundaries.packet(request), operator_boundaries.PROMPT
    )
    final = run_pass(
        "adjudication",
        operator_boundaries.recheck(request, report, prior, second),
        operator_boundaries.PROMPT + operator_boundaries.RECHECK,
    )
    boundaries = [dict(y, prior=x) for x, y in zip(prior, final, strict=True)]
    print(
        stage(
            SimpleNamespace(report=report, catalog=catalog),
            out,
            raw,
            verified,
            enriched,
            first,
            second,
            pairs,
            decisions,
            snapshot,
            boundaries,
        )
    )
    print(Counter(x["grade"] for x in second), Counter(x["kind"] for x in final))


if __name__ == "__main__":
    main()
