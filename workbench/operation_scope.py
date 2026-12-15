"""Small, verifiable constraints on titles. Match expression shapes, never fixture names."""

import re

from . import thresholds

PREVIOUS = "akg.result-scope/2"
BOUNDARIES = "akg.result-scope/3"
WITNESSES = "akg.result-scope/4"
CLAIMS = "akg.result-scope/5"
COMPARISONS = "akg.result-scope/6"
POLICY = "akg.result-scope/7"
COMPARISON_POLICIES = (COMPARISONS, POLICY)
CLAIM_POLICIES = (CLAIMS, *COMPARISON_POLICIES)
WITNESS_POLICIES = (WITNESSES, *CLAIM_POLICIES)
ARGUMENT_POLICIES = (BOUNDARIES, *WITNESS_POLICIES)
VERSIONS = (PREVIOUS, *ARGUMENT_POLICIES)
NOTES = {
    "last_by_key": "按键写入状态，后值覆盖前值。没有同键求和或统计个数的操作。",
    "threshold": "按阈值比较选出满足条件的记录。没有计算接近程度或变化趋势。",
    "aggregate_gap": "差值的一端使用下层累加结果的绝对值。参与累加的明细对象未必是结果所属对象。",
}
REASONS = {
    "aggregation": "标题暗示汇总或计数，实际使用同键覆盖，需复核操作。",
    "proximity": "标题暗示接近程度或趋势，仅查到阈值判断。",
    "member_scope": "标题把下层明细对象作为本层结果范围，需核对累加范围。",
    "below_reference": "已发现小于参照值仍可入选的构造样本，不能把筛选解释为超过参照值。",
    "inclusive": "取等也会入选，不能用严格超过描述筛选。",
    "unlinked": "标量没有与汇总明细关联的标识，所属对象尚无证据。",
    "quantitative": "标题给出数值边界或方向。请把精确阈值、等号和绝对值留在可核对的公式中。",
}


def expression(report, method):
    root = report["returns"].get(method, {}).get("root", {})
    if root.get("op") == "return_value":
        return root["children"][0]
    return {}


def scope(report, unit, hints, metrics, attributes, policy=POLICY):
    entry = unit["entry"]
    value = expression(report, entry)
    names = {h["term"]: h["label"] for h in hints}
    own = [r for r in [*metrics, *attributes] if r["method"] == entry]
    if not own:
        return

    def bound(kind, rows, detail=()):
        terms = sorted({r["term"] for r in rows})
        if set(terms) <= names.keys():
            return dict(
                policy=policy,
                operation=kind,
                constraint=NOTES[kind],
                required_refs=terms,
                detail={t: names[t] for t in sorted(detail)},
            )

    op = value.get("op")
    if op == "set_sorted" and {"group_key", "text_condition", "numeric_condition"} <= {
        r.get("role") for r in own
    }:
        return bound("last_by_key", own)
    if op == "select_set" and value["children"][0]["op"] in {"gt", "ge", "le", "lt"}:
        if {r.get("operand") for r in own} >= {"x", "y"}:
            constraint = bound("threshold", own)
            if constraint and policy in ARGUMENT_POLICIES:
                constraint["constraint"] += (
                    "标题只写筛选操作和对象，不写数值、方向或比较边界，精确条件见公式。"
                )
            if (
                constraint
                and policy in WITNESS_POLICIES
                and (plan := thresholds.derive(report, unit, metrics))
            ):
                witness = next(
                    (t for t in plan["cases"] if 0 < t["x"] < t["y"] and t["selected"]),
                    None,
                )
                constraint["boundary"] = dict(
                    fields=plan["fields"],
                    subjects=sorted(
                        {names[r["term"]] for r in own if r.get("operand") == "x"}
                    ),
                    equality=plan["equality"],
                    includes_equality=plan["includes_equality"],
                    below_example=witness,
                    unit=plan["unit"],
                )
                constraint["constraint"] += "边界样本仅按公式构造，不是现场取数。"
                if witness:
                    constraint["constraint"] += (
                        "小于参照值也可入选，不能断言超过参照或发生异常。"
                    )
            return constraint
    if op == "subtract":
        right = value["children"][1]
        if right["op"] != "abs":
            return
        call = right["children"][0]
        if "unit" not in call or not (
            type(call["unit"]) is int
            and 0 <= call["unit"] < len(report["units"])
            and call.get("site") in unit["site_ids"]
            and call.get("callee") == report["units"][call["unit"]]["entry"]
        ):
            return
        method = call["callee"]
        if expression(report, method).get("op") not in {"fold_add", "fold_subtract"}:
            return
        operands = [r for r in metrics if r["method"] == method]
        detail = {r["term"] for r in operands if r["operand"] == "y"}
        if detail and any(r["operand"] == "x" for r in operands):
            constraint = bound("aggregate_gap", [*own, *operands], detail)
            if (
                constraint
                and policy in WITNESS_POLICIES
                and all(
                    r.get("operand") == "scalar"
                    and r.get("key") is None
                    and r.get("identity") is None
                    for r in own
                )
            ):
                constraint["unlinked_scalar"] = dict(
                    objects=sorted({names[r["term"]] for r in own}),
                    fields=sorted({r["field"] for r in own}),
                    contributors=sorted({names[r["term"]] for r in operands}),
                )
                constraint["constraint"] += (
                    "标量没有随明细核对的标识。不得根据间接来源为它补写所属对象。"
                )
            return constraint


def inherited_limits(inputs, describe):
    """Only propagate limits for verified direct arguments, never unrelated callees."""
    return [
        dict(
            parameter=t["parameter"],
            candidate=s["candidate"],
            **{k: r[k] for k in ("boundary", "unlinked_scalar") if k in r},
        )
        for t in inputs
        for s in t["producers"]
        if (r := describe(s["candidate"]))
        and ("boundary" in r or "unlinked_scalar" in r)
    ]


def conflict(bound, title):
    kind = bound["operation"]
    if kind == "last_by_key" and re.search(
        "汇总|合计|求和|总和|累加|计数|平均|最大值|最小值|统计数量", title
    ):
        return "aggregation"
    if kind == "threshold" and re.search("接近|逼近|临近|趋近|近似|相近|趋势", title):
        return "proximity"
    if (
        kind == "threshold"
        and bound.get("policy") in (BOUNDARIES, *CLAIM_POLICIES)
        and re.search(
            r"[%‰≥≤><]|百分之|千分之|[零〇一二三四五六七八九十两0-9]+成|[0-9]+\.[0-9]+|超过|高于|低于|大于|小于|越过|不足|不低于|不超过|达到|超出",
            title,
        )
    ):
        return "quantitative"
    if (
        kind == "aggregate_gap"
        and any(name.casefold() in title for name in bound["detail"].values())
        and not re.search("合计|累计|累加|汇总|总和|加权|合并|净值", title)
    ):
        return "member_scope"
