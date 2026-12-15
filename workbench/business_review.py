"""Read-only review notes for one graph revision. Never infer a business contract."""

from .recovery import TYPE

TYPES = {
    "I": "整数",
    "J": "长整数",
    "D": "双精度数",
    "F": "浮点数",
    "Z": "布尔值",
    "Ljava/lang/String;": "文本",
    "Ljava/util/Set;": "去重集合",
    "Ljava/util/Map;": "键值映射",
    "Ljava/util/List;": "列表",
    "V": "无返回值",
}


def signature(entry):
    _, sep, tail = entry.partition("(")
    args, end, output = tail.partition(")")
    types = TYPE.findall(args)
    if (
        not sep
        or not end
        or "".join(types) != args
        or not (output == "V" or TYPE.fullmatch(output))
    ):
        return "入口参数未恢复", "返回类型未恢复"
    inputs = "、".join(TYPES.get(t, t) for t in types)
    return (
        f"{len(types)} 个形参（{inputs}），需确认业务含义与取值来源"
        if types
        else "无显式形参，数据范围和时间上下文仍需核实"
    ), TYPES.get(output, output)


def review_sheet(node, candidates, inputs, users):
    proof = node.get("derived") or {}
    review = proof.get("discovery_review") or {}
    r = review.get("latest")
    if not r:
        return None
    role = {
        "unit": "独立业务候选",
        "support": "辅助逻辑，先核对调用方是否需要单独复用",
        "review": "业务边界待核",
    }.get(r.get("role"), "业务边界待核")
    args, result = signature(proof["entry"])

    def related(items):
        names = list(dict.fromkeys(f"#{v['candidate_id']} {v['label']}" for v in items))
        return "、".join(names[:12]) + ("（仅列前 12 项）" if len(names) > 12 else "")

    objects = [
        m["label"]
        + (
            "（" + "、".join(m["catalog_fields"][:6]) + "）"
            if m["catalog_fields"]
            else ""
        )
        for m in candidates[:12]
    ]
    business = [
        ("业务推测", r.get("hypothesis") or "用途待核"),
        ("复用边界", role),
        ("对象与字段候选", "、".join(objects) or "未找到可追溯的目录候选"),
        ("判断依据", r.get("basis") or "暂无模型解释"),
        ("请业务人员确认", r.get("gap") or "请核实适用范围和输出含义"),
    ]
    if users:
        business.append(("结果被谁使用", related(users)))
    mappings = (node.get("logic_ir") or {}).get("mappings", [])
    design = [("应用入口", args)]
    if inputs:
        design.append(("内部依赖 · 由实现获取", related(inputs)))
    boundaries = review.get("boundaries") or []
    entry = next((b for b in boundaries if b.get("call") is None), None)
    if "参数" in str([r.get("basis"), r.get("operator")]) and args.startswith("无显式"):
        design.append(
            (
                "参数辨析",
                "模型提到的参数未出现在应用入口，需追溯内部调用，不能直接作为工具入参",
            )
        )
    if entry:
        design.append(("应用内部取值推测", entry["inputs"]))
    if boundaries:
        gaps = {g["name"] for g in proof.get("boundary_gaps", [])}
        for b in boundaries:
            if b["kind"] in ("rule", "composite") and b["name"] not in gaps:
                design.append(
                    ("可复用算子候选 · " + b["name"], b["basis"] + " " + b["gap"])
                )
        if gaps:
            design.append(("实现位置待核", "、".join(sorted(gaps))))
        if all(b["kind"] == "support" for b in boundaries):
            design.append(
                ("算子边界", "模型仅识别到辅助逻辑，需判断整个业务单元是否值得封装")
            )
    elif r.get("operator"):
        design.append(("计算规则推测", r["operator"]))
    output = entry["output"] if entry else "业务输出定义待核"
    design.extend(
        [
            ("应用返回 · " + result, output),
            (
                "取数与字段",
                "、".join(
                    f"{m['field']} 对应 {m['model']}.{m['column']}"
                    for m in mappings[:12]
                )
                + "（草稿映射，需核对）"
                if mappings
                else "无字段映射。目录候选不能直接用作取数绑定",
            ),
            (
                "转换前核对",
                "区分调用方提供的业务条件与应用内部取数，确认结果含义、异常处理和授权范围。用相同条件对照原应用的结果。",
            ),
        ]
    )
    return dict(
        business=business,
        design=design,
        source=f"{node['label']} · 候选 #{proof['candidate']} · {proof['entry']} · 报告 {proof['report']} · 审计 {review.get('audit') or '未知'} · 算子审计 {review.get('boundary_audit') or review.get('audit') or '未知'} · 草稿修订 {node['revision']}",
    )
