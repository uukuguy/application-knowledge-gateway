"""Isolated synthetic end-to-end experiment with the configured AKG model."""

import argparse
from copy import deepcopy
from itertools import combinations
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer import discovery_review as review, semantic, logic, operator_boundaries
from analyzer.field import encode
from analyzer.logic_evidence import Evidence, counts
from workbench.settings import Settings
from workbench.scan import dependencies
from .fixture import Fixture
from .guard import check

RULES = """
hypothesis 只填简短中文业务候选名（不超过26字）。业务口径未证实用 gap 说明。outside_calls 是候选集合外部调用此入口的调用点，多个入口被同一调用者并列调用时关注独立输出。数据投影形成独立清单可为 unit，只有纯展示拼接本身为 support。consumes 是真实消费下层结果的候选编号。不得因字段未完全绑定丢弃有价值的计算。所有业务解释均为推测。区分完整业务入口和内部片段。上层独立消费的清单是业务单元，即使用拼接格式返回。是否单独提取算子另按纯计算及其复用性评估，operator 请指出可复用的计算部分，保留所有关键条件。未提供列契约和单位字典。必须逐项核对公式。数组下标从0开始，描述时始终保留下标，禁止把[1]叫首项。合并多来源时名称涵盖全部来源，不能把多路合并缩窄为某一路。下层对象标签不能证明标量归属。涉及多个独立对象的综合状态不应强行归给某一个对象。目录匹配仅是线索，区分“达到某比例”与“超过额定值”。
"""
SUPPLEMENT = """
prior 是同一入口上轮推测，仍须保留既有逻辑。observations 为合成试验补充。reads 是有序取数调用路径，branches 是已核对的跳转点及两个方向计数，result 是同入口内仅表示相等的编号，arguments 为辅助调用位置、参数索引、同位置等价组。缺少记录不能推出未执行。根据新增证据完善解释和疑问。禁止按测试次数提级。若仍不能消除原缺口应保留等级。程序已另列运行统计。basis 只描述公式的可靠部分，不要重复观察数据、推论相等组编号的数值含义、宣布未发生分支或比较返回值是否相同。若原假设范围过窄，依据公式修改。grade 的合法值仅为 确定完备、极高、较高、低、未评估。"""


def observations(env):
    from .hints import project
    from .run import synthetic, run, state_eval, ENTRIES

    records = list(synthetic(dict.fromkeys((5, 6, 7), env), group_arguments=True))
    trial = project(env, records)
    ledger = Evidence(env.report, env.catalog, env.inputs)
    ledger.add(trial, digest(trial))
    baseline = ledger.snapshot()
    # Extra input from the previously observed uncovered start-day comparison.
    args = (4, "A", "B")
    result = run(env, "channels", dict(state_eval.FIXTURE), args, synthetic=True)
    next(x for x in records if x["entry"] == ENTRIES["channels"])["cases"].append(
        dict(case="before_start", params=list(args), **result)
    )
    extended = project(env, records, early_day=True)
    check(
        all(
            a == b[: len(a)]
            for a, b in zip(trial["units"], extended["units"], strict=True)
        ),
        "prior cases changed",
    )
    final = Evidence(env.report, env.catalog, env.inputs)
    final.add(extended, digest(extended))
    snapshot = final.snapshot()
    check(
        [x["logic"] for x in baseline["units"]]
        == [x["logic"] for x in snapshot["units"]],
        "static IR changed",
    )
    return extended, snapshot


def requests(report, catalog):
    request = review.packet(report, catalog)
    entries = {u["entry"] for u in report["units"]}
    for row, unit in zip(request["items"], report["units"], strict=True):
        row["outside_calls"] = [
            i
            for i, c in enumerate(report["calls"])
            if c["callee"] == unit["entry"] and c["caller"] not in entries
        ]
        row["consumes"] = [x["candidate"] for x in dependencies(report, unit)]
    return request


def augment(request, prior, trial):
    from .discovery_stage import observed

    enriched = deepcopy(request)
    for r, x, cases in zip(enriched["items"], prior, trial["units"], strict=True):
        r["prior"] = x
        r["statistics"] = observed(cases)
        r["observations"] = [
            dict(
                reads=[path for path, _, _ in c["reads"]],
                branches=c["branches"],
                arguments=c["arguments"],
                result=c["result"],
                outcome={
                    "returned": "正常返回",
                    "number": "数值解析异常",
                    "guard": "守卫异常",
                    "index": "索引异常",
                    "null": "空值异常",
                }[c["outcome"]],
                params=c["params"],
            )
            for c in cases
        ]
    return enriched


def pair_request(request, rows):
    items = []
    for a, b in combinations(request["items"], 2):
        x, y = a["id"], b["id"]
        if not set(a["evidence"]["catalog_terms"]).intersection(
            b["evidence"]["catalog_terms"]
        ):
            continue
        items.append(dict(id=len(items), left=x, right=y))
    units = [
        dict(**r, hypothesis=x["hypothesis"])
        for r, x in zip(request["items"], rows, strict=True)
    ]
    return dict(units=units, items=items)


def reviewer(revision, out, replay, model=None, baseline=None, *, reuse_passes=None, output_format=None):
    audits = {}

    def ask(name, request, prompt, *, validator=None):
        reuse = baseline if name in ("static", "supplement", "pairs") else None
        if (
            name == "boundaries"
            and baseline
            and (baseline / "boundaries.json").exists()
        ):
            reuse = baseline
        if reuse_passes is not None:
            reuse = baseline if name in reuse_passes else None
        reading = replay or reuse is not None
        path = (reuse or out) / (name + ".json")
        required = "只输出一个 JSON 对象，顶层严格只有 items 键，禁止添加 type 或说明。"
        if reading:
            audit = json.loads(path.read_bytes())
            attempt = audit["attempt"]
            check(type(attempt) is int and 0 <= attempt <= 2, "invalid attempt")
        for step in range(3):
            if reading and step != attempt:
                continue
            instruction = (
                prompt
                + required
                + ("上轮格式未通过，严格遵守规定的键、数据类型和枚举。" * step)
            )
            options = {}
            if output_format is not None:
                options["response_format"] = output_format(name, request)
            ref = digest([revision, instruction, request, *options.values()])
            if reading:
                check(
                    ref == audit["request"]
                    and digest(audit["response"]) == audit["response_sha"],
                    "audit mismatch",
                )
            else:
                result, actual = semantic.complete(
                    model, request, system_prompt=instruction, **options
                )
                audit = dict(
                    attempt=step,
                    request=ref,
                    model=actual,
                    profile=model["profile_revision"],
                    response=result,
                    response_sha=digest(result),
                )
            try:
                if validator is not None:
                    rows = validator(request, audit["response"])
                elif name in ("boundaries", "adjudication"):
                    rows = operator_boundaries.validate(request, audit["response"])
                else:
                    rows = review.validate(
                        request, audit["response"], pairs=name == "pairs"
                    )
            except (TypeError, ValueError):
                if reading:
                    raise
                (out / f"{name}.rejected-{step}.json").write_bytes(encode(audit))
                if step == 2:
                    raise
                continue
            if not replay:
                (out / path.name).write_bytes(encode(audit))
            break
        audits[name] = audit
        check(
            len({(a["profile"], a["model"]) for a in audits.values()}) == 1,
            "model changed",
        )
        print(name, len(rows), digest(audit)[:12], flush=True)
        return rows

    return audits, ask


def run_all(env, out, replay, baseline=None, *, compare_to=None):
    report = env.report
    raw = (env.root / "states.json").read_bytes()
    logic.replay_source(report, raw, report["package_sha256"])
    if not replay:
        root = Path(os.environ.get("AKG_DIR", Path.home() / ".config/akg/local-dev"))
        cfg = Settings("local-dev", root / "private", root / "state", os.environ)
        model = cfg.models[cfg.selection["llm"]]
    audits, ask = reviewer(
        env.revision, out, replay, None if replay else model, baseline
    )
    request = requests(report, env.catalog)
    first = ask("static", request, review.PROMPT + RULES)
    trial, snapshot = observations(env)
    print("supplement", counts(snapshot), flush=True)
    second = ask(
        "supplement", augment(request, first, trial), review.PROMPT + RULES + SUPPLEMENT
    )
    pairs = pair_request(request, second)
    decisions = ask(
        "pairs",
        pairs,
        review.PAIR
        + " items 的 left 和 right 引用 units 中的 id。只给 items 的每对编号判定。输出每项只写 id、decision、basis，不要复述 left、right。",
    )
    # A historical three-pass run may only be replayed against its existing stage.
    legacy = (
        replay
        and (out / "stage/drafts.sqlite3").is_file()
        and not any(
            (out / f"{name}.json").exists() for name in ("boundaries", "adjudication")
        )
    )
    boundaries = None
    if not legacy:
        boundaries = ask(
            "boundaries",
            operator_boundaries.packet(request),
            operator_boundaries.PROMPT,
        )
        checked = ask(
            "adjudication",
            operator_boundaries.recheck(request, report, boundaries, second),
            operator_boundaries.PROMPT + operator_boundaries.RECHECK,
        )
        boundaries = [
            dict(final, prior=prior)
            for final, prior in zip(checked, boundaries, strict=True)
        ]
    if not replay or compare_to is not None:
        (out / "scan.json").write_bytes(raw)
        for name, value in dict(
            report=report, catalog=env.catalog, trial=trial, snapshot=snapshot
        ).items():
            if compare_to is not None:
                check(
                    encode(value) == (compare_to / (name + ".json")).read_bytes(),
                    name + " differs",
                )
            (out / (name + ".json")).write_bytes(encode(value))
    return raw, audits, request, first, second, pairs, decisions, snapshot, boundaries


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--replay", action="store_true")
    mode.add_argument(
        "--baseline",
        type=Path,
        help="replay the three previous assessments and review boundaries only",
    )
    p.add_argument("--stage", action="store_true")
    p.add_argument(
        "--attach",
        type=Path,
        help="append verified operator evidence to unchanged synthetic imports",
    )
    args = p.parse_args()
    if args.attach and not (args.replay and args.stage):
        p.error("--attach requires --stage --replay")
    os.umask(0o077)
    out = args.out.resolve()
    if out.is_relative_to(Path(__file__).resolve().parents[2]) or args.out.is_symlink():
        p.error("use an external private directory")
    if not args.replay:
        out.mkdir(parents=True, mode=0o700)
    with TemporaryDirectory() as tmp:
        env = Fixture(Path(tmp))
        results = run_all(env, out, args.replay, args.baseline)
        if args.stage:
            from .discovery_stage import stage

            print(stage(env, out, *results))
            if args.attach:
                from .discovery_stage import attach_boundaries

                print(
                    attach_boundaries(args.attach, env.report, results[1], results[-1])
                )


if __name__ == "__main__":
    main()
