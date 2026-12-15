"""Evidence for separate questions. No score, inferred approval or execution pathway."""

from collections import Counter
import json
import re

from akg.knowledge import digest

OUTCOMES = ("pass", "fail", "unknown", "truncated", "unsupported")
PRODUCTION = {
    "business_definition": ("业务口径", "由业务方确认对象、指标、单位及缺值含义。"),
    "effective_window": ("适用范围", "核对应用版本、生效窗口和业务时区。"),
    "return_contract": ("返回契约", "核对服务端列序、类型、主键和空值规则。"),
    "independent_verification": (
        "现场独立对拍与盲测",
        "对同日同权限的参照清单逐项比对，并使用保留窗口复验。",
    ),
    "permission_equivalence": ("权限等价", "核对身份、组织、行级范围和授权有效期。"),
    "business_approval": ("业务签认", "取得绑定本版实现和口径的业务签认。"),
}
HEX = re.compile(r"[0-9a-f]{64}")


def replay_for(db, key, report):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovery_replays'"
    ).fetchone():
        return None
    row = db.execute(
        "SELECT package, revision FROM discovery_replays WHERE draft=? AND report=?",
        (key, report),
    ).fetchone()
    if row and HEX.fullmatch(row[0]) and row[1] == digest([key, report, row[0]]):
        return row[0]


def trial_for(db, key, report):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='synthetic_trials'"
    ).fetchone():
        return None
    row = db.execute(
        "SELECT revision,payload FROM synthetic_trials WHERE draft=? AND report=?",
        (key, report),
    ).fetchone()
    if row:
        try:
            payload = json.loads(row[1])
        except (ValueError, TypeError, RecursionError):
            return
        if (
            isinstance(payload, dict)
            and digest(payload) == row[0]
            and payload.get("report") == report
            and payload.get("draft") == key
        ):
            return payload


def trial_counts(ir, trial):
    """Recompute the comparison from per-case digests. Never trust a stored pass count."""
    if not trial:
        return None
    if (
        set(trial)
        != {
            "schema",
            "report",
            "draft",
            "entry",
            "observed",
            "cases",
            "suite",
            "executable",
            "fixture",
        }
        or trial["schema"] != "akg.synthetic-trial/1"
        or trial["report"] != ir["report"]
        or trial["entry"] != ir["entry"]
        or trial["observed"] != ir["observed"]
        or trial["executable"] is not False
        or not isinstance(trial["suite"], str)
        or not HEX.fullmatch(trial["suite"])
        or not isinstance(trial["fixture"], str)
        or not re.fullmatch("[a-z0-9.-]{1,64}", trial["fixture"])
        or not isinstance(trial["cases"], list)
        or not 0 < len(trial["cases"]) <= 4096
    ):
        return None
    ids, passed = set(), 0
    for case in trial["cases"]:
        if (
            not isinstance(case, dict)
            or set(case) != {"id", "expected", "actual"}
            or not all(isinstance(v, str) and HEX.fullmatch(v) for v in case.values())
            or case["id"] in ids
        ):
            return None
        ids.add(case["id"])
        passed += case["actual"] == case["expected"]
    return dict(
        total=len(ids),
        matched=passed,
        different=len(ids) - passed,
        fixture=trial["fixture"],
        suite=trial["suite"],
        revision=digest(trial),
    )


def unknown(codes):
    if set(codes) & {"budget", "query_budget", "query_depth"}:
        return "truncated"
    if set(codes) & {
        "unsupported",
        "unsupported_query",
        "exception_handler",
        "control_flow",
        "cycle",
        "query_cycle",
    }:
        return "unsupported"
    return "unknown"


def assessment(ir, view, *, replayed=None, trial=None, hints=(), metrics=()):
    """Separate records for implementation, data, synthetic behavior and authority."""
    records = []
    scope = dict(entry=ir["entry"], report=ir["report"], observed=ir["observed"])

    def add(key, layer, label, status, question, *, rules=(), refs=(), **notes):
        evidence = sorted({ir["report"], *refs})
        records.append(
            dict(
                id=digest([ir["entry"], key])[:20],
                key=key,
                layer=layer,
                label=label,
                status=status,
                next_check=question,
                rule_ids=sorted(c["id"] for c in rules),
                evidence=evidence,
                **notes,
            )
        )

    clauses = ir["clauses"]
    groups = {
        kind: [c for c in clauses if c["kind"] == kind]
        for kind in ("return", "dependency", "access", "repair")
    }
    gaps = sorted({g["kind"] for g in ir["gaps"]})
    add(
        "replay",
        "static",
        "原扫描包重放",
        "pass" if replayed else "unknown",
        "用独立交付的 SHA-256 校验扫描包，再根据锚点重建报告。",
        refs=[replayed] if replayed else [],
    )
    if groups["access"]:
        read_gaps = [
            r["gap"]
            for r in view["derived"].get("query", {}).get("reads", [])
            if "gap" in r
        ]
        read_gaps.extend(view["derived"].get("query", {}).get("gaps", []))
        add(
            "access",
            "static",
            "取数位置与条件" if "query" in view["derived"] else "总线调用位置",
            unknown(read_gaps) if read_gaps else "pass",
            "核对调用点、条件和实参来源。",
            rules=groups["access"],
        )
    if groups["dependency"]:
        add(
            "dependency",
            "static",
            "下层返回值用途",
            "pass"
            if all(d["kind"] == "value" for d in ir["dependencies"])
            else "unknown",
            "检查下层返回值是否参与本层计算，另核副作用。",
            rules=groups["dependency"],
        )
    add(
        "return",
        "static",
        "入口返回表达式",
        "pass" if groups["return"] else unknown(gaps),
        "检查全部返回分支及异常路径。",
        rules=groups["return"],
    )
    if groups["repair"]:
        add(
            "repair",
            "static",
            "回退分支位置",
            "pass",
            "分别覆盖空引用、空值、主备冲突和两列都缺失。",
            rules=groups["repair"],
        )
    add(
        "coverage",
        "static",
        "所分析路径的覆盖",
        unknown(gaps) if gaps else "pass",
        "复查未恢复的方法及动态调用。",
        gaps=gaps,
    )
    query = view["derived"].get("query")
    functions = view["derived"].get("functions")
    if functions:
        states = {s["status"] for s in functions}
        add(
            "function_links",
            "static",
            "函数目标与返回值的联系",
            "unsupported"
            if "unsupported" in states
            else "unknown"
            if "bound_only" in states
            else "pass",
            "核对目标完整签名、捕获参数、使用位置和最终返回式。绑定目标不证明函数曾运行。",
            rules=[r for r in clauses if r["kind"] == "function"],
        )
    pipeline = view["derived"].get("pipeline")
    decisions = view["derived"].get("state_decisions")
    if decisions:
        tokens = [t for d in decisions["decisions"] for t in d["codes"]]
        known = sum(t["label"] is not None for t in tokens)
        add(
            "state_codes",
            "synthetic",
            "状态码与分支位置",
            "pass" if decisions["complete"] else "unknown",
            f"合成码表可对照 {known}/{len(tokens)} 个位置。核对条件顺序、重复键覆盖与短路边界。正式状态含义待核。",
            refs=[decisions["book"]],
            rules=[r for r in clauses if r["kind"] == "branch"],
        )
    if pipeline and pipeline.get("conversion"):
        scale = pipeline["conversion"]
        unit = scale["output"] or "尚未核实"
        add(
            "unit_conversion",
            "synthetic",
            "合成输入与缩放后的单位",
            "pass" if scale["output"] else "unknown",
            f"输入单位为 {scale['source']}，逐行除以 {scale['divisor']}，输出单位为 {unit}。请核对实际口径。",
            refs=[pipeline["revision"]],
        )
    if query:
        matched = (
            query["reads"]
            and not query["gaps"]
            and all(r.get("term") and not r.get("gap") for r in query["reads"])
        )
        add(
            "query_labels",
            "model",
            "查询列与目录标签",
            "pass" if matched else "unknown",
            "逐一核对来源对象及选取列和条件列。",
            refs=[h["catalog"] for h in hints],
        )
    else:
        add(
            "catalog",
            "model",
            "目录对象线索",
            "pass" if hints else "unknown",
            "补充同一修订的对象目录和调用点依据。",
            refs=[h["catalog"] for h in hints],
        )
    attrs = view["derived"].get("attributes", [])
    title = view["derived"].get("result_scope")
    if title:
        reason = title["reason"]
        abstained = title["decision"] == "abstain"
        action = "未采用名称" if reason else "模型弃答" if abstained else "建议待审"
        summary = "、".join(title["outputs"]) + "共同提供返回列。"
        if title["filters"]:
            summary += "、".join(title["filters"]) + "只参与筛选。"
        if title["first_conflict"]:
            summary += "初答与来源范围冲突，已单独复核一次。"
        add(
            "title_scope",
            "model",
            "标题范围初筛 · " + action,
            "fail" if reason else "unknown" if abstained else "pass",
            summary + "请核对多路合并结果的统一业务含义。",
            refs=[title["audit"], *[a["revision"] for a in attrs]],
            rules=groups["return"],
        )
    operation = view["derived"].get("operation_scope")
    if operation:
        from .operation_scope import REASONS

        reason = operation["reason"]
        abstained = operation["decision"] == "abstain"
        action = "未采用名称" if reason else "模型弃答" if abstained else "建议待审"
        summary = operation["constraint"]
        if operation["first_conflict"]:
            summary += "初答有冲突，已单独复核一次。"
        if reason:
            summary += REASONS.get(reason, "引用的目录未覆盖全部参与来源。")
        add(
            "operation_title",
            "model",
            "标题与操作初筛 · " + action,
            "fail" if reason else "unknown" if abstained else "pass",
            summary + "初筛仅检查显式冲突，仍需确认业务含义。",
            refs=[operation["audit"], *[r["revision"] for r in [*attrs, *metrics]]],
            rules=groups["return"],
        )
    comparison = view["derived"].get("catalog_review")
    if comparison:
        add(
            "catalog_review",
            "model",
            "独立目录的对象与字段对应关系",
            "unknown",
            "按实际读取列查找候选。核对对象身份、编码字典、有效日期和单位。目录同名不能确认业务对应关系。",
            refs=[
                comparison["projection"],
                comparison["contract"],
                comparison["snapshot"],
            ],
            rules=groups["access"],
        )
    if attrs:
        add(
            "synthetic_fields",
            "synthetic",
            "合成读列与字段角色" if pipeline else "合成筛选与关联字段",
            "pass",
            "核对来源列、标识体系与各参数的作用，不能凭同一列号推定关联。",
            refs=[a["revision"] for a in attrs],
            codes=sorted({a["code"] for a in attrs}),
        )
    if metrics:
        add(
            "synthetic_metrics",
            "synthetic",
            "合成指标核对记录",
            "pass",
            "合成核对仅限所列指标。",
            refs=[m["revision"] for m in metrics],
            codes=sorted({m["code"] for m in metrics}),
        )
    counts = trial_counts(ir, trial)
    outcome = ("fail" if counts["different"] else "pass") if counts else "unknown"
    add(
        "synthetic_trial",
        "synthetic",
        "合成样例独立对拍",
        outcome,
        "固定制品和输入，对比独立参照与恢复结果。",
        counts=counts,
        refs=[counts["revision"]] if counts else [],
    )
    for record in view["derived"].get("observations", []):
        live_sample = record["source"]["kind"] == "sqlite_snapshot"
        cases = record["cases"]
        passed = sum(case["status"] == "match" for case in cases)
        add(
            "runtime_sqlite" if live_sample else "runtime_synthetic",
            "experiment",
            "历史库输入 · 合成应用" if live_sample else "合成输入 · 合成应用",
            "pass" if passed == len(cases) else "fail",
            f"{passed}/{len(cases)} 组一致。仅比较已运行的输入和有独立依据的路径。未验证真实总线或现场应用。",
            refs=[record["revision"], record["observer"], record["check"]],
            rules=groups["return"],
        )
    for key in ir["blockers"]:
        add(key, "production", PRODUCTION[key][0], "unknown", PRODUCTION[key][1])
    records.sort(key=lambda r: r["id"])
    stats = Counter(r["status"] for r in records)
    if len({r["id"] for r in records}) != len(records) or not set(stats) <= set(
        OUTCOMES
    ):
        raise ValueError("ambiguous verification records")
    return dict(
        schema="akg.unit-checks/1",
        scope=scope,
        records=records,
        counts={status: stats[status] for status in OUTCOMES},
        revision=digest([scope, records]),
        complete=bool(records) and stats["pass"] == len(records),
        executable=False,
    )
