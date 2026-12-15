"""Read-only assessment of a synthetic GOAS binding against a pinned P10 operation."""

import json
from pathlib import Path

from akg.knowledge import digest

DESCRIPTOR = Path(__file__).with_name("config") / "acline-dev-measure-synthetic-v1.json"
PIN = "e2ad4f3e02789403070f10633b1edfe1c2d0d7b38697c065289e51b978135a1f"


def gaps(doc, op):
    binding = doc["binding"]
    if not (
        binding["mode"] == "independent"
        and binding["codec"] == "goas-synthetic/1"
        and doc["production_authorized"] is False
        and binding["reads"]
    ):
        raise ValueError("expected GOAS independent export")
    result = []
    signature = (
        op["source_service"].replace(".", "/")
        + "."
        + op["source_method"]
        + ":(Ldcloud/bigdata/measure/MeasDataRequest;)Lcom/alibaba/fastjson/JSONObject;"
    )
    for read in binding["reads"]:
        available = (
            read["method"] == op["source_method"] and signature in binding["anchors"]
        )
        result.append(
            dict(
                input=read["input"],
                method=read["method"],
                synthetic_key=read["key"],
                method_candidate=available,
                missing=(
                    ["verified_request_mapping", "typed_payload_to_business_fields"]
                    if available
                    else ["operation_descriptor"]
                ),
            )
        )
    return result


def usage(expression, source):
    """Summarize the same closed expressions the independent generator accepts."""
    fields = set()
    roles = []

    def visit(node):
        if not isinstance(node, list):
            return
        op, *args = node
        if op in ("select", "sum"):
            labels = (
                ("筛选值", "比较基准") if op == "select" else ("乘积左项", "乘积右项")
            )
            for spec, label in zip(args, labels):
                if spec["source"] == source:
                    roles.append(
                        f"{label}，第 {spec['key'] + 1} 列关联，第 {spec['column'] + 1} 列取值"
                    )
        elif op == "index" and args[0] == ["split", ["read", source]]:
            fields.add(args[1][1] + 1)
        elif op == "if" and args[1] == ["read", source]:
            roles.append("条件成立时读取备用值")
        for child in args:
            visit(child)

    visit(expression)
    if fields:
        roles.append("分隔后使用第 " + "、".join(map(str, sorted(fields))) + " 项")
    return "，".join(roles) or "原始文本输入"


def assess(binding, plan, calls):
    # The descriptor is a deployed artifact. Never resolve it from a request or a sibling repo.
    try:
        op = json.loads(DESCRIPTOR.read_bytes())
        if op.pop("descriptor_sha256") != PIN or digest(op) != PIN:
            raise ValueError("unverified descriptor")
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        return dict(
            status="unavailable", binding_ready=False, production_authorized=False
        )
    inputs = gaps(dict(binding=binding, production_authorized=False), op)
    for item, read in zip(inputs, binding["reads"], strict=True):
        first, anchor = (calls[i] for i in read["sites"])
        source = first["caller"]
        if (
            source not in plan["sources"]
            or first["callee"] != anchor["caller"]
            or anchor["callee"] not in binding["anchors"]
        ):
            raise ValueError("inconsistent read path")
        item["source"] = source
        item["usage"] = usage(plan["expression"], source)
        item["sites"] = read["sites"]
    return dict(
        status="synthetic",
        operation=op["operation_id"],
        revision=op["revision"],
        descriptor_sha256=PIN,
        required_params=op["request_schema"]["required"],
        inputs=inputs,
        binding_ready=False,
        production_authorized=False,
    )
