"""Check locally generated synthetic previews against Java, stdio, and a temporary Gateway."""

from contextlib import closing
from verification.probes.fixture import Fixture, ENTRIES, codes, key as fingerprint
from workbench.drafts import Conflict, InvalidDraft
from data_gateway.provider_access import ProviderGrant, access_scope
from workbench.conversion import convert
from base64 import b64decode
from workbench.drafts import Drafts
from workbench.graph import stored_graph
from pathlib import Path
import socket
import tempfile
import asyncio
import sys
import json
import os
from zipfile import ZipFile
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.memory import create_connected_server_and_client_session
from data_gateway.server import create_server
from data_gateway.service import Gateway


def compare_jvm(env, request, plan, result):
    (name,) = [name for name, entry in ENTRIES.items() if entry == plan["units"][0]]
    inputs = {}
    for source, value in request["batch"].items():
        label = source.split(".")[-1].split(":")[0]
        inputs[label] = (
            value
            if isinstance(value, str)
            else ";".join(",".join(map(str, row)) for row in value)
        )
    records, salt = env.invoke(name, inputs, trace=False)
    if isinstance(result, list):
        value = "[" + ", ".join(result) + "]"
    elif isinstance(result, dict):
        value = codes()[result["code_index"]]
    else:
        value = str(result)
    assert records[-1] == ["done", fingerprint(salt, value)], name


async def test(store, key, root, env):
    q = dict(key=key, action="design")
    d = convert(store, q)
    q.update(
        base=d["base"],
        design=d["design"],
        batch=d["batch"],
        action="trial",
        confirmed=True,
    )
    if d["plan"] is None:
        try:
            convert(store, q)
        except InvalidDraft:
            return 0
        raise AssertionError("unsupported preview accepted")
    t = convert(store, q)
    compare_jvm(env, q, d["plan"], t["result"])
    if d["plan"]["shape"] == "object":
        # External fixture inputs for validation only. No business label is supplied to AKG.
        seen = {t["result"]["code_index"]}
        for power, energy in [(90, "0,0,0"), (89, "0,0,0"), (89, "0,,0")]:
            sample = dict(
                lines=[["A", 1, power]],
                ratings=[["A", 100]],
                members=[["A", -1]],
                limit=",100",
                energy=energy,
                backup="8",
            )
            batch = {k: sample[k.split(".")[-1].split(":")[0]] for k in d["batch"]}
            variant = dict(q, batch=batch)
            value = convert(store, variant)["result"]
            compare_jvm(env, variant, d["plan"], value)
            seen.add(value["code_index"])
        assert len(seen) == 3
        print("combined decision matched all three synthetic outcomes")
    stale = dict(
        q,
        action="export",
        revision=t["revision"],
        design=dict(q["design"], title="changed"),
    )
    try:
        convert(store, stale)
    except Conflict:
        pass
    else:
        raise AssertionError("stale export")

    res = convert(store, dict(q, action="export", revision=t["revision"]))
    path = root / res["filename"]
    path.write_bytes(b64decode(res["archive"]))
    child = StdioServerParameters(
        command=sys.executable, args=["-I", str(path)], cwd=str(root)
    )
    async with (
        stdio_client(child) as (read, write),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        (tool,) = (await session.list_tools()).tools
        reply = await session.call_tool(tool.name, {})
        assert not reply.isError and reply.structuredContent["result"] == t["result"], (
            reply
        )
        assert (await session.call_tool(tool.name, {"extra": 1})).isError
        print("stdio", d["design"]["title"], reply.structuredContent["result"])
    sys.path.insert(0, str(path))
    with ZipFile(path) as z:
        (name,) = [n for n in z.namelist() if n.endswith("/gateway.json")]
        reg = root / "gateway.json"
        reg.write_bytes(z.read(name))
    config = root / "config.json"
    config.write_text(
        json.dumps({"toolset_sources": [str(reg)], "limits": {"cache_path": None}})
    )
    os.environ["DATA_GATEWAY_STATE_DIR"] = str(root)
    server = create_server(Gateway.from_file(config), port=0)
    async with create_connected_server_and_client_session(server) as client:
        assert tool.name in {t.name for t in (await client.list_tools()).tools}
        val = await client.call_tool(tool.name, {})
        assert val.structuredContent == reply.structuredContent, val
        print("gateway", tool.name)
    with access_scope(ProviderGrant(frozenset({"unrelated"}))):
        assert tool.name not in {item.name for item in await server.list_tools()}
    if os.getenv("CAPSTONE_SRC"):
        from verification.integration import capstone

        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            sock.listen()
            provider = json.loads(reg.read_bytes())["metadata"]["provider_id"]
            server = create_server(
                Gateway.from_file(config), port=sock.getsockname()[1]
            )
            await capstone(
                root,
                server,
                sock,
                preview=(provider, tool.name, reply.structuredContent),
            )
    sys.path.pop(0)
    return 1


async def main():
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    for envkey in list(os.environ):
        if envkey.startswith("DATA_GATEWAY_"):
            del os.environ[envkey]
    if os.getenv("CAPSTONE_SRC"):
        sys.path.insert(0, str(Path(os.environ["CAPSTONE_SRC"]).resolve()))
    path = Path(sys.argv[1]).resolve()
    assert (path / "drafts.sqlite3").is_file()
    store = Drafts(path)
    with closing(store.connect()) as db:
        g = stored_graph(db)
    with tempfile.TemporaryDirectory() as build:
        env = Fixture(Path(build))
        report = "91f0e9c568726752e46a18e23a62c19a56f4771c1c87946066acbe5ce1f95e0d"
        total = matched = 0
        for n in g["nodes"]:
            if n.get("derived", {}).get("report") == report or (
                n.get("operator_kind") == "calculation" and n.get("report") == report
            ):
                with tempfile.TemporaryDirectory() as folder:
                    matched += await test(store, n["id"], Path(folder), env)
                    total += 1
        assert matched >= 5 and total >= 10
        print(
            f"{total} reviewed, {matched} passed Java + stdio + gateway, {total - matched} design only"
        )


if __name__ == "__main__":
    asyncio.run(main())
