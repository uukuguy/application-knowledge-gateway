"""Bind a returned helper to its argument producers without using model titles."""

from workbench.argument_evidence import bind, contrasts
from workbench import decision_cases, operation_scope

POLICY = "akg.argument-flow/1"
LEGEND = (
    "argument_flow.inputs 对应入口传给判定方法的实参。value 是直接传值，nonempty 是非空标记，"
    "empty 是空标记，expression 只按所列公式理解。producers 为直接来源，upstream 是该来源用到的更下层结果。"
    "下层弃答时仍以已恢复的公式为准，不得把间接来源替换成直接输入。"
    "single_changes 仅比较判定方法的实参，每对样本只有标明的一个实参不同，"
    "same_arguments 表示实参相同而取数路径不同。样本序号从零开始。"
    "这些是合成局部对照，不能用于推断正式分级含义。待核问题询问未知口径，勿重新猜测或复述输入。"
)


def comparison_inputs(report, data, candidate, flow, catalog):
    """Only use checks for the same candidate, catalog, and bound source slot."""
    shape = decision_cases.structure(report, report["units"][candidate["id"]], flow)
    if not shape:
        return

    def value(index):
        producer = data["candidates"][index]
        values = [
            v
            for v in producer.get("synthetic_value_checks", ())
            if v["method"] == producer["entry"]
            and v in candidate.get("synthetic_value_checks", ())
        ]
        return values[0] if len(values) == 1 else None

    guards = decision_cases.bind_guards(report, flow, shape, value)
    if not guards:
        return
    for g in guards:
        if g["transform"] == "value":
            reads = value(g["candidate"])["reads"]
            terms = sorted({r["term"] for r in reads})
            source = data["candidates"][g["candidate"]]["entry_evidence"]
            if not (
                set(terms) <= set(source["catalog_terms"])
                and set(g["fields"]) <= set(source["checked_fields"])
            ):
                return
            g["subjects"] = [catalog[k]["label"] for k in terms]
    return guards


def attach(report, data, catalog):
    for c in data["candidates"]:
        ev = c["entry_evidence"]
        args = ev.get("state_arguments")
        if not args:
            continue
        flow = bind(
            report,
            c["id"],
            args,
            lambda index: data["candidates"][index]["entry_evidence"],
        )
        if not flow:
            continue
        inputs = flow["inputs"]
        if "synthetic_trials" in c:
            flow.update(contrasts(c["synthetic_trials"]))
        c["argument_flow"] = flow
        data["argument_policy"] = POLICY
        if any(
            not s["formulas"] or s.get("gap") for t in inputs for s in t["producers"]
        ):
            c["allow_title"] = False
        if "result_scope" not in c and ev["catalog_terms"]:
            tested = {
                term
                for item in inputs
                if item["transform"] in ("empty", "nonempty")
                for producer in item["producers"]
                for term in data["candidates"][producer["candidate"]]["entry_evidence"][
                    "catalog_terms"
                ]
            }
            c["result_scope"] = dict(
                policy=POLICY,
                operation="helper_decision",
                constraint="直接实参和更下层来源须分开。只概括本层判定，问题只询问未确认的业务含义。",
                required_refs=ev["catalog_terms"],
                detail={
                    "tested": [catalog[k]["label"] for k in sorted(tested)],
                    "other": [
                        catalog[k]["label"]
                        for k in ev["catalog_terms"]
                        if k not in tested
                    ],
                },
            )

            # Keep a lower unit's constraints even when it has no proposed title.
            inherited = operation_scope.inherited_limits(
                inputs, lambda i: data["candidates"][i].get("result_scope")
            )
            if inherited:
                c["result_scope"]["input_limits"] = inherited
                c["result_scope"]["constraint"] += (
                    "input_limits 是对应实参的限制。below_example 是按表达式构造的低于参照仍入选的例子。"
                    "unlinked_scalar 没有把标量归给 contributors 的关联依据。"
                )
                if data.get("scope_policy") in operation_scope.CLAIM_POLICIES:
                    c["result_scope"]["scope_policy"] = data["scope_policy"]
                    c["result_scope"]["constraint"] += (
                        "限制同时适用于问题和未决项。集合判空只能证明存在入选记录。"
                        "不要把未经证实的异常或归属写成已有标记或字段名。"
                    )
            if data.get("scope_policy") in operation_scope.COMPARISON_POLICIES and (
                guards := comparison_inputs(report, data, c, flow, catalog)
            ):
                bound = c["result_scope"]
                bound.update(scope_policy=data["scope_policy"], comparisons=guards)
                bound["constraint"] += (
                    "comparisons 是从判定表达式和实参来源恢复的条件。"
                    "按 parameter 区分阈值、单位和绝对值，不得把常量移到另一个实参。"
                    "所有输入已传入，后续条件可能短路。标题概括判定，保留未确认的业务含义。"
                )
            if missing := ev.get("missing_links"):
                bound = c["result_scope"]
                bound.update(scope_policy=data["scope_policy"], missing_links=missing)
                bound["constraint"] += (
                    "missing_links 指出标记和标量之间没有可核对的关联键。"
                    "marker 只表示集合判空的结果，scalar 不带集合成员身份。"
                    "不要把两者写成一个对象的指标。"
                )
