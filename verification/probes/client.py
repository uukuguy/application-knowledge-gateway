"""Connect to the separately built preview using stdio, including from a machine without Java."""

from contextlib import asynccontextmanager
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from .akg_line_selector import select_line_ids_by_voltage
from .selection import NAME, contract


@asynccontextmanager
async def connect(package, checksum):
    # Execute only a copy of this build's independently identified archive, in an empty cwd.
    content = Path(package).read_bytes()
    if sha256(content).hexdigest() != checksum:
        raise ValueError("unexpected preview archive")
    with TemporaryDirectory() as folder:
        path = Path(folder) / "preview.pyz"
        path.write_bytes(content)
        child = StdioServerParameters(
            command=sys.executable, args=["-I", str(path)], cwd=folder
        )
        async with (
            stdio_client(child) as (read, write),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            listing = await session.list_tools()
            (tool,) = listing.tools
            revision = tool.inputSchema["properties"]["expected_revision"]["const"]
            want = contract(revision)
            if (
                tool.name != NAME
                or tool.description != want["description"]
                or tool.inputSchema != want["inputSchema"]
                or tool.outputSchema != want["outputSchema"]
                or tool.annotations.readOnlyHint is not True
                or tool.annotations.destructiveHint is not False
                or tool.annotations.idempotentHint is not True
                or tool.annotations.openWorldHint is not False
            ):
                raise ValueError("unexpected MCP contract")
            yield session, revision


async def verify(package, proof, rows=()):
    async with connect(package, proof["archive"]) as (session, revision):
        if proof["revision"] != revision:
            raise ValueError("stale preview")
        test = dict(
            lines=[
                dict(line_id=k, voltage_kv=v)
                for k, v in (("Z", 110), ("X", 220), ("Z", 110), ("A", 110))
            ],
            voltage_kv=110,
            expected_revision=revision,
        )

        def accepted(ids):
            return dict(
                line_ids=ids,
                count=len(ids),
                revision=revision,
                production_authorized=False,
            )

        for args, ids in [(test, ["Z", "Z", "A"]), (dict(test, lines=[]), []), *rows]:
            direct = select_line_ids_by_voltage(args["lines"], args["voltage_kv"])
            if direct != ids:
                raise ValueError("unexpected direct selector result")
            reply = await session.call_tool(
                NAME, dict(args, expected_revision=revision)
            )
            if reply.isError or reply.structuredContent != accepted(ids):
                raise ValueError("unexpected operator result")
        denied = [
            (NAME, dict(test, expected_revision="0" * 64)),
            ("probe_all", test),
            (NAME, dict(test, query="forbidden")),
            (NAME, dict(test, voltage_kv=True)),
            (NAME, dict(test, voltage_kv=1.0)),
            (NAME, dict(test, lines=[{"line_id": "A", "voltage_type": 110}])),
            (NAME, dict(test, lines=test["lines"] * 65)),
        ]
        for name, args in denied:
            if not (await session.call_tool(name, args)).isError:
                raise ValueError("unexpected acceptance")
        return dict(
            name=NAME,
            revision=revision,
            archive=proof["archive"],
            confirmed=2 + len(rows),
            rejected=len(denied),
            authorized=False,
        )
