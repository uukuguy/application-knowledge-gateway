"""Discover boundaries from a fixed, synthetic application and an allowlisted catalog."""

from pathlib import Path
from copy import deepcopy
import argparse
import json
import os
from types import SimpleNamespace
from akg.knowledge import digest
from analyzer import discovery_review as review, operator_boundaries, logic
from analyzer.discover import identify
from analyzer.receive import unpack
from analyzer.logic_evidence import Evidence
from verification.probes.discovery_run import RULES, requests, reviewer, pair_request
from verification.probes.discovery_stage import stage
from workbench.settings import Settings
from . import alignment

ROOT = Path(__file__).parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--sha", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--replay", action="store_true")
    mode.add_argument(
        "--baseline", type=Path, help="reuse exact static and first alignment audits"
    )
    args = parser.parse_args()
    os.umask(0o077)
    base = args.directory.resolve()
    if base.is_relative_to(ROOT.resolve().parents[1]):
        parser.error("use an external private directory")
    raw = (base / "pulse.json").read_bytes()
    report = identify(
        unpack(raw, args.sha),
        (ROOT / "anchors.txt").read_text().splitlines(),
        ["dcloud/", "com/alibaba/"],
    )
    report["package_sha256"] = args.sha
    logic.replay_source(report, raw, args.sha)
    receipt = json.loads((base / "runtime.json").read_text())
    if (
        receipt["points"] != 10
        or receipt["matched"] != 3
        or receipt["source_calls"] != 1
    ):
        raise ValueError("missing gateway verification")
    catalog = receipt["catalog"]
    controls = json.loads((base / "controls.json").read_text())
    if controls["artifacts"] != {a["name"]: a["sha256"] for a in report["artifacts"]}:
        raise ValueError("control artifacts differ")
    request = requests(report, catalog)
    out = base / "discovery"
    out.mkdir(mode=0o700, exist_ok=args.replay)
    cfg = Settings("dky3-dev", base / "unused", base / "unused", {})
    model = cfg.models[cfg.defaults["llm"]]
    if model["model"] != "deepseek-v41" or cfg.defaults["gateway"] != "dky3-trial":
        raise ValueError("unexpected intranet profile")
    audits, ask = reviewer(
        digest(report),
        out,
        args.replay,
        model,
        args.baseline,
        reuse_passes={"static", "alignment"},
    )
    first = ask("static", request, review.PROMPT + RULES)
    guesses = ask(
        "alignment",
        alignment.request(controls["trials"]),
        alignment.PROMPT,
        validator=alignment.validate,
    )
    counter = alignment.counterexamples(controls["trials"], guesses)
    if any(item["mismatches"] for item in counter["items"]):
        guesses = ask(
            "alignment_review",
            counter,
            alignment.PROMPT + alignment.RECHECK,
            validator=alignment.validate,
        )
    alignment_evidence = alignment.verify(
        guesses, controls["trials"], controls["holdout"]
    )
    enriched = deepcopy(request)
    rows = enriched["items"]
    if any(len(x["outside_calls"]) != 1 for x in rows):
        raise ValueError("ambiguous display order")
    order = sorted(rows, key=lambda x: report["calls"][x["outside_calls"][0]]["offset"])
    for i, row in enumerate(order):
        row["prior"] = first[row["id"]]
        row["frame_evidence"] = alignment_evidence
        row["probes"] = [
            dict(sequence=t["sequence"], frame=t["frame"], result=t["values"][i])
            for t in controls["trials"]
        ]
    enriched["window"] = {
        k: receipt[k] for k in ("points", "source_calls", "matched", "unit", "quality")
    }
    second = ask(
        "supplement",
        enriched,
        review.PROMPT
        + RULES
        + "frame_evidence 是模型提出并通过独立样本验证的 frame 列与时序数列的关系，unknown 为未证实。仅在本实验中适用。结合列关系命名，区分各差值的含义。probes是同一程序的合成对照，sequence为时间顺序数列，frame为调用返回，result是本入口实测输出。按证据比较不同输入对输出及分支的影响，结合目录、依赖和下层结果推测各项用途，避免只复述数组位置。window 只含隔离网关窗口汇总。不得推测物理单位或生产规则。",
    )
    pairs = pair_request(enriched, second)
    decisions = ask(
        "pairs",
        pairs,
        review.PAIR
        + " items 的 left 和 right 引用 units 中的 id。只给 items 的每对编号判定。输出每项只写 id、decision、basis，不要复述 left、right。",
    )
    prior = ask(
        "boundaries", operator_boundaries.packet(enriched), operator_boundaries.PROMPT
    )
    final = ask(
        "adjudication",
        operator_boundaries.recheck(enriched, report, prior, second),
        operator_boundaries.PROMPT + operator_boundaries.RECHECK,
    )
    boundaries = [dict(y, prior=x) for x, y in zip(prior, final, strict=True)]
    if any(
        a["model"] != model["model"] or a["profile"] != model["profile_revision"]
        for a in audits.values()
    ):
        raise ValueError("intranet model changed")
    snapshot = Evidence(report, catalog, {}).snapshot()
    print(
        stage(
            SimpleNamespace(report=report, catalog=catalog),
            out,
            raw,
            audits,
            request,
            first,
            second,
            pairs,
            decisions,
            snapshot,
            boundaries,
            namespace="pulse-national",
            observations=rows,
            window=enriched["window"],
        )
    )


if __name__ == "__main__":
    main()
