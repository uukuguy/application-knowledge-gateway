"""Build a standalone, synthetic MCP example without opening application JARs."""

import asyncio
from base64 import b64decode
from io import BytesIO
import json
import os
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from data_gateway.provider_access import ProviderGrant, access_scope
from verification.integration import build, capstone
from workbench.conversion import convert
from workbench.drafts import Drafts
from .fixture import JAVA, ROOT, STUBS, tool
from .java_equivalence import REPORT


async def main():
    if not __debug__:
        raise RuntimeError("enable assertions")
    for k in list(os.environ):
        if k.startswith("DATA_GATEWAY_"):
            del os.environ[k]
    db, key, out = sys.argv[1:]
    store = Drafts(Path(db).resolve())
    assert store.path.is_file()
    info = convert(store, dict(key=key, action="design"))
    binding = info["independent"]
    if (
        not binding
        or REPORT not in info["sheet"]["source"]
        or not binding["entry"].endswith(".heavy:()Ljava/util/Set;")
    ):
        raise ValueError(
            "this independent sample is only for the verified synthetic selection"
        )
    data = convert(
        store,
        dict(
            key=key,
            action="independent",
            base=info["base"],
            design=info["design"],
            confirmed=True,
        ),
    )
    with ZipFile(BytesIO(b64decode(data["archive"]))) as z:
        registration = json.loads(z.read("gateway.json"))
        folder = Path(out).resolve() / registration["id"]
        if folder.is_relative_to(Path(__file__).resolve().parents[2]):
            raise ValueError("choose output outside repository")
        folder.mkdir(parents=True, mode=0o700, exist_ok=False)
        for name in (
            "__init__.py",
            "provider.py",
            "BusinessProgram.java",
            "Selected.java",
            "Host.java",
            "gateway.json",
            "contract.json",
        ):
            (folder / name).write_bytes(z.read(name))
    # Compile SDK stubs directly. No application JARs, scanner or original classpath.
    tool(
        [
            "javac",
            "--release",
            "8",
            "-proc:none",
            "-cp",
            folder,
            "-d",
            folder / "classes",
            *[ROOT / "offline" / (name + ".java") for name in STUBS],
            JAVA / "BusBinding.java",
            folder / "BusinessProgram.java",
            folder / "Selected.java",
            folder / "Host.java",
        ]
    )
    assert not (folder / "classes/goas").exists()
    sample = folder / "sample.properties"
    sample.write_text("lines=A,1,-90;B,1,89\nratings=A,100;B,100\n")
    (folder / "README.txt").write_text(
        "仅用于合成试验，不可用于现场取数。需要 Java 8 或以上及 Python mcp 1.30.0。\n在当前目录启动 MCP stdio 服务：python -I provider.py\n用 tools/list 获得名称，tools/call 传入 {}。每次读取 sample.properties，合成调用记录在 calls.txt。\n"
    )
    child = StdioServerParameters(
        command=sys.executable,
        args=["-I", str(folder / "provider.py")],
        cwd=str(folder),
    )
    async with (
        stdio_client(child) as (read, write),
        ClientSession(read, write) as client,
    ):
        await client.initialize()
        (item,) = (await client.list_tools()).tools
        expected = (await client.call_tool(item.name, {})).structuredContent
        assert expected["result"] == ["A"]
        old = sample.read_text()
        sample.write_text(old.replace("-90", "0").replace("89", "90"))
        assert (await client.call_tool(item.name, {})).structuredContent["result"] == [
            "B"
        ]
        sample.write_text(old)
    sys.path.insert(0, str(folder.parent))
    with TemporaryDirectory() as tmp, socket.socket() as sock:
        root = Path(tmp)
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        server = build(root / "isolated", [registration], sock.getsockname()[1])
        with access_scope(ProviderGrant(frozenset({"unrelated"}))):
            assert item.name not in {t.name for t in await server.list_tools()}
        assert (await server.call_tool(item.name, {})).structuredContent == expected
        if os.getenv("CAPSTONE_SRC"):
            sys.path.insert(0, str(Path(os.environ["CAPSTONE_SRC"]).resolve()))
            await capstone(
                root, server, sock, preview=(registration["id"], item.name, expected)
            )
    (folder / "calls.txt").unlink(missing_ok=True)
    print("standalone demo", folder)


if __name__ == "__main__":
    asyncio.run(main())
