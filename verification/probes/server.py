"""Standalone preview in the generated archive. Never joins a production registry."""

import asyncio
import json
import logging
from pathlib import Path
import sys
from zipfile import ZipFile
from hashlib import sha256

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

import selector_template as template
from selection import NAME, content_id, contract, dispatch


def evidence():
    # The archive is a reviewed build artifact, never a file selected by a tool request.
    with ZipFile(Path(sys.argv[0])) as archive:
        if sorted(archive.namelist()) != sorted((*template.FILES, "preview.json")):
            raise ValueError("unexpected preview contents")
        meta = json.loads(archive.read("preview.json"))
        code = {k: sha256(archive.read(k)).hexdigest() for k in template.FILES}
    revision = meta.pop("revision")
    if not (
        meta["schema"] == template.SCHEMA
        and NAME == template.NAME
        and template.matches(meta)
        and content_id([template.DEFINITION, template.ROLES]) == meta["operator"]
        and meta["code"] == code
        and meta["authorized"] is False
        and meta["validation"]["counterexample_detected"] is True
        and content_id(meta) == revision
    ):
        raise ValueError("inconsistent preview metadata")
    return revision


async def main():
    revision = evidence()
    server = Server("akg-operator-preview")
    tool = types.Tool(**contract(revision))

    @server.list_tools()
    async def tools():
        return [tool]

    # Reject undeclared fields, booleans, non-integer JSON numbers and stale revisions
    # without reflecting arbitrary request data in an SDK validation error.
    @server.call_tool(validate_input=False)
    async def call(name, arguments):
        try:
            return dispatch(name, arguments, revision)
        except ValueError:
            return types.CallToolResult(
                isError=True,
                content=[
                    types.TextContent(
                        type="text", text="请核对工具修订、线路标识和整数 kV 输入。"
                    )
                ],
            )

    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    asyncio.run(main())
