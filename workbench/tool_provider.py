"""Run the exported preview with Python and mcp 1.30.0 over stdio."""

import asyncio


from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from .tool_binding import load, preview


async def main():
    data = load("preview.json")
    spec = data["tool"]
    server = Server("akg-synthetic-preview")

    @server.list_tools()
    async def tools():
        return [types.Tool(**spec)]

    @server.call_tool(validate_input=False)
    async def call(name, arguments):
        if name != spec["name"] or arguments != {}:
            return types.CallToolResult(
                isError=True,
                content=[
                    types.TextContent(type="text", text="工具名或参数不符合本版契约")
                ],
            )
        return preview()

    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
