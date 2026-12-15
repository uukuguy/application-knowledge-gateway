"""Project a pinned, synthetic-only trial into a masked, replayable model request."""

from collections import defaultdict
from hashlib import sha256
import json
import re

from workbench import step_checks
from . import metrics
from .contextual import digest
from .field import encode
from .returns import parameters

LEGACY = "akg.synthetic-runtime/1"
GROUPED = "akg.synthetic-runtime/2"
SCHEMA = "akg.synthetic-runtime/3"
LIMIT = 128 * 1024
LEGEND = (
    "synthetic_trials 只来自隔离的合成对拍，未访问生产。按入口分组，顺序没有业务含义。"
    "params 为各参数位置的等价组。reads 按实际取数顺序列出 [调用点路径,行数,输入等价组]。"
    "result 是返回等价组，异常时为 null。组号按首次出现分配，只能在同一入口的同一参数位置、"
    "同一取数路径或同一返回列内判断相等，不能算大小或跨组比较。多个输入同时变化不能归因于一个输入。"
    "branches 为 [方法序号,偏移,跳转次数,顺行次数]，方法序号从本项 evidence_methods 的 0 开始。"
    "callbacks 为 [创建偏移,调用次数,正常返回次数]，arguments 为已对拍的 [调用偏移,形参序号]。"
    "只展示已核对的局部事件，缺少记录不能推断未执行。path_checked 为假时仅核对了结果或异常。"
    "同结果可能来自不同路径。只据静态证据及这些样本提出待核问题，不能扩大 allow_title 或推断生产口径。"
)


def require(ok):
    if not ok:
        raise ValueError("inconsistent or unapproved synthetic runtime evidence")


def load(path, revision):
    require(path and revision and path.stat().st_size <= LIMIT)
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == revision)
    value = json.loads(raw)
    require(raw == encode(value))
    return value


def integer(n, upper=256):
    return type(n) is int and 0 <= n <= upper


def group(groups, n):
    # Canonical first-seen ordinals exclude arbitrary numbers and skipped groups.
    require(integer(n, len(groups)))
    groups.add(n)


def check_cases(report, unit, candidate, cases, schema):
    require(isinstance(cases, list) and 1 <= len(cases) <= 32)
    argc = len(parameters(unit["entry"]))
    methods = unit["evidence_methods"]
    calls = report["calls"]
    sites = set(unit["site_ids"])
    callback_sites = {
        f["offset"]
        for f in report.get("functions", {}).get("sites", [])
        if f["caller"] == unit["entry"]
        and f["status"] == "consumed"
        and f["target"] in methods  # JDK combiners have no application callback trace.
    }
    arguments = [
        [a["call"], a["parameter"]]
        for a in candidate["entry_evidence"].get("state_arguments", [])
    ]
    jumps = {
        (i, pc)
        for i, method in enumerate(methods)
        for pc, kind, _ in report["facts"].get(method, [])
        if kind == "jump"
    }
    allowed = step_checks.sites(report, unit) if schema == SCHEMA else {}
    groups = defaultdict(set)
    row_counts = {}
    for case in cases:
        require(
            isinstance(case, dict)
            and set(case)
            == {
                "params",
                "reads",
                "outcome",
                "result",
                "branches",
                "callbacks",
                "arguments",
                "path_checked",
            }
            | ({"steps"} if schema == SCHEMA else set())
            and all(
                isinstance(case[k], list)
                for k in ("params", "reads", "branches", "callbacks", "arguments")
            )
            and len(case["params"]) == argc
            and 1 <= len(case["reads"]) <= 64
            and case["outcome"] in ("returned", "index", "number", "guard", "null")
        )
        for i, number in enumerate(case["params"]):
            group(groups[i], number)
        if case["outcome"] == "returned":
            group(groups["return"], case["result"])
        else:
            require(case["result"] is None)
        for path, rows, number in case["reads"]:
            require(
                isinstance(path, list)
                and 1 <= len(path) <= 64
                and all(type(i) is int and i in sites for i in path)
                and calls[path[0]]["caller"] == unit["entry"]
                and calls[path[-1]]["callee"] in unit["anchors"]
                and all(
                    calls[a]["callee"] == calls[b]["caller"]
                    for a, b in zip(path, path[1:])
                )
                and integer(rows)
            )
            group(groups[tuple(path)], number)
            require(row_counts.setdefault((tuple(path), number), rows) == rows)
        seen = set()
        for method, offset, jumped, sequential in case["branches"]:
            require(
                type(method) is type(offset) is int
                and (method, offset) in jumps - seen
                and integer(jumped)
                and integer(sequential)
                and jumped + sequential > 0
            )
            seen.add((method, offset))
        steps = case.get("steps", [])
        require(isinstance(steps, list) and len(steps) <= 64)
        events = []
        for index, pc, kind, count in steps:
            require(
                integer(index, len(methods) - 1)
                and kind in step_checks.KINDS
                and integer(count)
            )
            events.append((methods[index], pc, kind, count))
        require(
            step_checks.valid(
                allowed,
                events,
                [(r[0], r[1]) for r in case["reads"]],
                case["outcome"] == "returned",
                complete=schema == SCHEMA,
            )
        )
        remaining = callback_sites.copy()
        visited = False
        for offset, count, returned in case["callbacks"]:
            require(
                type(offset) is int
                and offset in remaining
                and integer(count)
                and integer(returned, count)
            )
            visited |= count > 0
            remaining.remove(offset)
        require(
            not remaining
            and all(type(x) is int for pair in case["arguments"] for x in pair)
            and all(
                isinstance(pair, list) and len(pair) == (2 if schema == LEGACY else 3)
                for pair in case["arguments"]
            )
            and [a[:2] for a in case["arguments"]] == arguments
            and case["path_checked"] is bool(seen or arguments or visited or steps)
        )
        if schema != LEGACY:
            for call, parameter, number in case["arguments"]:
                group(groups["argument", call, parameter], number)


def attach(report, catalog, inputs, data, evidence, revision, masked):
    """No runtime data may change the static naming gate or operator eligibility."""
    require(
        masked is True
        and data.get("grounding")
        and inputs
        and isinstance(evidence, dict)
        and set(evidence)
        == {
            "schema",
            "report",
            "package",
            "check",
            "observer",
            "units",
            "source",
            "executable",
            "production_verified",
        }
        and evidence["schema"] in (LEGACY, GROUPED, SCHEMA)
        and evidence["source"] == "synthetic"
        and evidence["executable"] is False
        and evidence["production_verified"] is False
        and evidence["report"] == digest(report)
        and evidence["package"] == report["package_sha256"]
        and re.fullmatch("[a-f0-9]{64}", evidence["observer"])
        and evidence["check"] == digest(metrics.verify(report, catalog, inputs))
        and isinstance(evidence["units"], list)
        and len(evidence["units"]) == len(report["units"])
        and len(encode(evidence)) <= LIMIT
        and digest(evidence) == revision
    )
    for unit, candidate, cases in zip(
        report["units"], data["candidates"], evidence["units"], strict=True
    ):
        check_cases(report, unit, candidate, cases, evidence["schema"])
        candidate["synthetic_trials"] = cases
    # Bind provenance to the trace without exposing hashes to the model.
    data["runtime_sha256"] = revision
