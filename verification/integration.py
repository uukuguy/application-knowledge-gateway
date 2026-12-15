"""Isolated wheel + real gateway + optional Capstone. All operational rows are synthetic."""

import asyncio
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile

import uvicorn
from mcp.shared.memory import create_connected_server_and_client_session

from data_gateway.controlled_read import ReadBinding, composed_read
from data_gateway.http_middleware import BearerMiddleware
from data_gateway.platform_execution import source_read
from data_gateway.provider_access import ProviderGrant, access_scope
from data_gateway.server import create_server
from data_gateway.service import Gateway

ROOT = Path(__file__).resolve().parent
CALLS = []
SAMPLE = "changed.json"
CARD = "describe_application_knowledge"
SOURCE = "read_fixture_inventory"
REPLAY = "compare_fixture_inventory"


def read_fixture_inventory():
    source_read()
    CALLS.append(1)
    return {"status": "ok", "data": json.loads((ROOT / SAMPLE).read_text())}


def fixture_contract(tool, provider):
    return {
        "contract_version": 1,
        "id": tool,
        "title": tool,
        "description": "Synthetic verification only",
        "provider": provider,
        "version": "1",
        "metadata": {"provider_id": provider},
        "tools": [
            {
                "name": tool,
                "description": "Synthetic verification only",
                "input_schema": {"type": "object", "additionalProperties": False},
                "output_schema": {"type": "object"},
                "annotations": {
                    "readOnlyHint": True,
                    "destructiveHint": False,
                    "openWorldHint": False,
                },
                "environment_required": False,
                "execution": {"kind": "local", "target": "__main__:" + tool},
            }
        ],
    }


def build(directory, contracts, port):
    directory.mkdir()
    os.environ["DATA_GATEWAY_STATE_DIR"] = str(directory)
    paths = []
    for contract in contracts:
        path = directory / (contract["id"] + ".json")
        path.write_text(json.dumps(contract))
        paths.append(str(path))
    config = directory / "config.json"
    config.write_text(
        json.dumps({"toolset_sources": paths, "limits": {"cache_path": None}})
    )
    return create_server(Gateway.from_file(config), port=port)


def replay(revision):
    from akg.compare import compare
    from synthetic import classify

    @composed_read(ReadBinding(SOURCE, "fixture", revision))
    async def compare_fixture_inventory(read):
        result = await read({})
        assert result["status"] == "ok"
        reference = json.loads((ROOT / "reference.json").read_text())
        candidate = result["data"]
        if SAMPLE == "input.json":
            candidate = classify(candidate)
        return {"status": "ok", "data": compare(reference, candidate)}

    return compare_fixture_inventory


async def capstone(directory, server, sock, *, preview=None):
    from capstone_agent.data_gateway_mcp import DataGatewayMcp

    token = secrets.token_hex(24)
    service = BearerMiddleware(
        server.streamable_http_app(),
        secrets.token_hex(24),
        grants={token: {"providers": [preview[0]] if preview else ["akg", "fixture"]}},
    )
    http = uvicorn.Server(
        uvicorn.Config(service, log_level="error", timeout_graceful_shutdown=2)
    )
    task = asyncio.create_task(http.serve(sockets=[sock]))
    try:
        async with asyncio.timeout(15):
            while not http.started:
                if task.done():
                    await task
                    raise RuntimeError("Failed to start isolated gateway")
                await asyncio.sleep(0.01)
            conn = directory / "test-connection.json"
            conn.write_text(
                json.dumps(
                    {
                        "transport": "streamable-http",
                        "headers": {"Authorization": "Bearer " + token},
                        "url": f"http://127.0.0.1:{sock.getsockname()[1]}/mcp",
                    }
                )
            )
            conn.chmod(0o600)
            client = DataGatewayMcp(
                conn,
                {
                    "schema": "capstone-data-gateway/2",
                    "resource_id": "data-gateway",
                    "namespace": "data_gateway_",
                    "admission": "trusted-service-safe-effects",
                },
            )
            catalog = await client.prepare()
            assert "progressive" in catalog
            if preview:
                provider, name, expected = preview
                result = await client.call("data_gateway_" + name, {}, catalog)
                assert result["structuredContent"] == expected, result
                print("Capstone HTTP preview passed", provider, name)
                return
            for name, args in [(CARD, {"unit": "S07"}), (REPLAY, {}), (SOURCE, {})]:
                result = await client.call("data_gateway_" + name, args, catalog)
                packet = result["structuredContent"]
                assert packet["status"] == "ok", packet
                if name == CARD:
                    assert packet["data"]["executable"] is False
                if name == REPLAY:
                    assert len(packet["data"]["differences"]) == 3
            print(
                "Capstone HTTP discovery, knowledge, synthetic comparison and native read passed"
            )
    finally:
        http.should_exit = True
        await task


async def check(directory, sock):
    from akg.provider import registration

    port = sock.getsockname()[1]
    source = fixture_contract(SOURCE, "fixture")
    base = build(directory / "base", [source], port)
    entry = next(
        row
        for row in base._tool_manager.dispatch_snapshot().entries.values()
        if row["name"] == SOURCE
    )
    global compare_fixture_inventory, SAMPLE
    compare_fixture_inventory = replay(entry["tool_contract_revision"])
    contracts = [registration(), source, fixture_contract(REPLAY, "akg")]
    server = build(directory / "combined", contracts, port)
    async with create_connected_server_and_client_session(server) as client:
        names = {tool.name for tool in (await client.list_tools()).tools}
        assert {CARD, SOURCE, REPLAY} <= names
        knowledge = (await client.call_tool(CARD, {"unit": "S07"})).structuredContent
        assert knowledge["data"]["executable"] is False and not CALLS
        stale = await client.call_tool(
            CARD, {"unit": "S07", "expected_revision": "0" * 64}
        )
        assert stale.structuredContent["status"] == "error" and not CALLS
        result = (await client.call_tool(REPLAY, {})).structuredContent
        assert result["status"] == "ok" and result["data"]["status"] == "different", (
            result
        )
        assert len(result["data"]["differences"]) == 3 and len(CALLS) == 1
    with access_scope(ProviderGrant(frozenset({"akg"}))):
        denied = await server.call_tool(REPLAY, {})
        assert (
            denied.structuredContent["gaps"][0]["reason"] == "source_not_authorized"
            and len(CALLS) == 1
        )
    with access_scope(ProviderGrant(frozenset({"fixture"}))):
        assert CARD not in {tool.name for tool in await server.list_tools()}
        assert (await server.call_tool(SOURCE, {})).structuredContent["status"] == "ok"
    if os.getenv("CAPSTONE_SRC"):
        sys.path.insert(0, str(Path(os.environ["CAPSTONE_SRC"]).resolve()))
        await capstone(directory, server, sock)
    SAMPLE = "input.json"
    successful = (await server.call_tool(REPLAY, {})).structuredContent
    assert successful["data"]["status"] == "sample_match"
    assert successful["data"]["executable"] is False
    print("Synthetic direction and validity rules reproduced the fixture sample")
    before = len(CALLS)
    source["tools"][0]["description"] = "changed dependency"
    changed = build(directory / "changed", contracts, port)
    mismatch = await changed.call_tool(REPLAY, {})
    assert (
        mismatch.structuredContent["gaps"][0]["reason"] == "source_contract_changed"
        and len(CALLS) == before
    )
    print(
        "MCP wheel, revision guard, three differences, reduced grant and dependency drift passed"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    for key in list(os.environ):
        if key.startswith("DATA_GATEWAY_"):
            del os.environ[key]
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        root = Path(tmp)
        target = root / "installed"
        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "--offline",
                "--no-deps",
                "--target",
                str(target),
                "--python",
                sys.executable,
                sys.argv[1],
            ],
            check=True,
        )
        sys.path.insert(0, str(ROOT))
        sys.path.insert(0, str(target))
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        asyncio.run(check(root, sock))
