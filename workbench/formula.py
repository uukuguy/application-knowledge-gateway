"""Deterministic, non-executable display of a witnessed expression."""

INFIX = {
    "add": "+",
    "subtract": "−",
    "multiply": "×",
    "mul": "×",
    "lt": "<",
    "le": "≤",
    "eq": "=",
    "ne": "≠",
    "ge": "≥",
    "gt": ">",
}
FUNCTION = {
    "split": "拆分",
    "parse_int": "整数",
    "abs": "绝对值",
    "negate": "取负",
    "is_empty": "为空",
    "is_null": "为空引用",
    "not_null": "非空引用",
    "fold_add": "从零逐行累加",
    "fold_subtract": "从零逐行累减",
    "unbox_int": "整数拆箱",
    "cast": "转换",
    "field": "字段",
    "on_number_format": "数字异常回退",
}
ATOM = {
    "this": "当前实例",
    "null": "空引用",
    "comma": "逗号",
    "semicolon": "分号",
    "colon": "冒号",
    "current_row": "当前行",
    "reduce_sum": "相加",
    "reduce_min": "取较小值",
    "reduce_max": "取较大值",
    "static_field": "静态字段",
    "opaque_string": "字符串",
    "receiver": "调用实例",
}


def formula(tree):
    """Keep the order of noncommuting operands. No labels from model responses."""

    def render(node):
        op = node["op"]
        args = [render(c) for c in node.get("children", [])]
        if node.get("metric"):
            result = node["metric"]
            return f"{result['field']}[{result['column']}]@{node['offset']}"
        if op in ("literal", "decimal"):
            return str(node["value"])
        if op == "callback":
            return f"函数 @{node['offset']}(" + "，".join(args) + ")"
        if op == "map_rows":
            return f"{args[0]}，对每行应用{args[1]}"
        if op == "filter_rows":
            return f"{args[0]}，只保留{args[1]}返回真的行"
        if op == "append_rows":
            return f"依次遍历{args[0]}，若 {args[1]} 则追加{args[2]}，保留顺序和重复项"
        if op == "join_text":
            return f"{args[0]}，按原顺序用{args[1]}连接"
        if op == "concat_text":
            return "拼接(" + "、".join(args) + ")"
        if op == "as_double":
            return f"双精度({args[0]})"
        if op == "divide_double":
            return f"({args[0]} ÷ {args[1]})"
        if op == "state_code":
            return (
                "合成码 " + node["code_label"]
                if node.get("code_label")
                else "状态码 #" + str(node["value"])
            )
        if op in {"text_equals", "text_differs"}:
            test = "等于" if op == "text_equals" else "不等于"
            return f"{args[1]} {test} {args[0]}"
        if op == "set_sorted":
            return f"遍历{args[0]}，以{args[1]}为键，写入{args[2]}，同键以后值覆盖，按键排序"
        if op == "group_sorted":
            return (
                f"遍历{args[0]}，以{args[1]}为键，取{args[2]}，同键{args[3]}，按键排序"
            )
        if op == "parameter":
            return "参数 " + str(node["value"])
        if op == "unknown":
            side = node["value"]
            source = tree.get("sources", {}).get(side)
            if not source:
                return side
            metric = source.get("metric")
            term = metric["field"] if metric else "操作数 " + side
            return term + "[" + str(source["column"]) + "]"
        if op in ("return_value", "return_bool"):
            return args[0]
        if op == "select_set":
            return f"若 {args[0]} 则将{args[1]}加入返回集合"
        if op == "and":
            return " 且 ".join(args)
        if op == "list_sources":
            return "、".join(args)
        if op == "select_keys":
            return f"遍历{args[0]}，若 {args[1]} 则收集{args[2]}并去重"
        if op == "merge_keys":
            return f"遍历{args[0]}，若 {args[1]} 则收集{args[2]}，排序去重"
        if op in ("contains", "not_contains"):
            relation = "属于" if op == "contains" else "不属于"
            return f"{args[1]}{relation}{args[0]}"
        if op == "row_column":
            fields = sorted({c["field"] for c in node.get("attributes", [])})
            if len(fields) > 1:
                return f"当前行[{node['value']}]（{'／'.join(fields)}）"
            return (fields[0] if fields else "当前行") + f"[{node['value']}]"
        if op == "jump_if":
            return f"若 {args[0]} 则跳至 @{node['value']}"
        if op == "choose":
            return f"（若 {args[0]} 则 {args[1]} 否则 {args[2]}）"
        if op == "array_index":
            if node.get("attributes") and args:
                return node["attributes"][0]["field"] + "[" + args[1] + "]"
            return f"{args[0]}[{args[1]}]" if args else f"数组[{node['value']}]"
        if op in INFIX:
            return f"({args[0]} {INFIX[op]} {args[1]})"
        if op in ("call", "static_call"):
            if op == "call":
                args = args[1:]
            if "unit" in node:
                name = f"候选 #{node['unit']}"
            elif "site" in node:
                name = f"调用点 #{node['site']}"
            else:
                name = f"调用 @{node['offset']}"
            return name + ("(" + ", ".join(args) + ")" if args else "")
        if op in FUNCTION:
            return FUNCTION[op] + "(" + ", ".join(args) + ")"
        if op in ATOM:
            return ATOM[op] + (
                f" @{node['offset']}"
                if "offset" in node and op in ("opaque_string", "static_field")
                else ""
            )
        return "待核"

    return render(tree["root"])


def parameter_conditions(attributes):
    parts = []
    for row in attributes:
        if row["role"] != "predicate":
            continue
        left, right = row["field"], f"入口参数 {row['parameter']}"
        if row["left"] == "parameter":
            left, right = right, left
        parts.append(f"{left} {INFIX[row['op']]} {right}")
    return " 且 ".join(parts)
