"""Single-use local MCP preview over a synthetic batch fixed by the test harness."""

import asyncio
import json
from pathlib import Path
import sys

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from akg.knowledge import digest
from .capabilities import execute


def contract(draft):
    review = draft["review"]
    plan = draft["preview"]
    relation = {"ge": "≥", "gt": ">", "lt": "<", "le": "≤"}[plan["relation"]]
    return types.Tool(
        name="akg_preview_" + digest(draft)[:24],
        description=f"合成批次预览，业务推测为{review['hypothesis']}。按标识配对，满足 |x| × {plan['a']} {relation} y × {plan['b']} 时返回该标识，结果去重。基准缺失或非正时报错。无参数，不支持指定时段、范围或阈值。待核实信息包括{review['gap']}",
        inputSchema=dict(type="object", properties={}, additionalProperties=False),
        outputSchema=dict(
            type="object",
            properties=dict(
                ids=dict(type="array", items=dict(type="string"), uniqueItems=True),
                synthetic=dict(type="boolean", const=True),
                production_authorized=dict(type="boolean", const=False),
            ),
            required=["ids", "synthetic", "production_authorized"],
            additionalProperties=False,
        ),
        annotations=types.ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )


async def serve(path):
    data = json.loads(path.read_bytes())
    draft, batches = data["draft"], data["batches"]
    plan = draft["preview"]
    tool = (
        contract(draft)
        if plan
        and isinstance(batches, dict)
        and all(isinstance(batches.get(plan[k]["batch"]), list) for k in ("x", "y"))
        and draft["production_authorized"] is False
        else None
    )
    server = Server("akg-synthetic-capability")

    @server.list_tools()
    async def tools():
        return [tool] if tool else []

    @server.call_tool(validate_input=False)
    async def call(name, arguments):
        try:
            if not tool or name != tool.name or arguments != {}:
                raise ValueError
            return dict(
                ids=execute(plan, batches), synthetic=True, production_authorized=False
            )
        except (ValueError, KeyError, IndexError, OverflowError, TypeError):
            return types.CallToolResult(
                isError=True,
                content=[
                    types.TextContent(
                        type="text", text="调用条件或合成数据不符合要求，未产生结果。"
                    )
                ],
            )

    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(serve(Path(sys.argv[1])))
