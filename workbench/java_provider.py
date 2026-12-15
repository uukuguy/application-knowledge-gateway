"""MCP side of a single host-bound Java adapter. No class or endpoint selection."""

import json
from pathlib import Path

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server


async def serve(invoke):
    if not callable(invoke):
        raise ValueError("Java host binding required")
    contract = json.loads(Path(__file__).with_name("contract.json").read_bytes())
    spec = contract["tool"]
    server = Server("akg-java-adapter")

    @server.list_tools()
    async def tools():
        return [types.Tool(**spec)]

    @server.call_tool(validate_input=False)
    async def call(name, arguments):
        schema = spec["inputSchema"]
        try:
            if (
                name != spec["name"]
                or not isinstance(arguments, dict)
                or set(arguments) != set(schema["required"])
            ):
                raise ValueError
            args = []
            for key in schema["required"]:
                p = schema["properties"][key]
                v = arguments[key]
                if p["type"] == "integer":
                    if type(v) is not int or not p["minimum"] <= v <= p["maximum"]:
                        raise ValueError
                elif p["type"] == "boolean":
                    if type(v) is not bool:
                        raise ValueError
                elif not isinstance(v, str):
                    raise ValueError
                args.append(str(v))
        except ValueError:
            return types.CallToolResult(
                isError=True,
                content=[types.TextContent(type="text", text="入口参数不匹配")],
            )
        try:
            value = await invoke(args)
            return dict(result=value, revision=contract["revision"])
        except Exception:
            return types.CallToolResult(
                isError=True,
                content=[
                    types.TextContent(type="text", text="Java 调用失败，未生成业务结果")
                ],
            )

    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


def installed_host():
    """Use only the locally installed, classpath-bound Java bridge, outside AKG."""
    from base64 import b64encode
    from hashlib import sha256
    import os
    import subprocess

    root = Path(__file__).resolve().parent
    manifest = json.loads((root / "contract.json").read_bytes())
    jars = []
    for artifact in manifest["binding"]["dependencies"]:
        name = artifact["name"]
        if Path(name).name != name or not name.endswith(".jar"):
            raise ValueError("invalid artifact name")
        path = root / "lib" / name
        if sha256(path.read_bytes()).hexdigest() != artifact["sha256"]:
            raise ValueError("application revision changed")
        jars.append(str(path))
    classpath = os.pathsep.join([str(root / "classes"), *jars, str(root / "sdk" / "*")])

    async def invoke(args):
        body = b"".join(b64encode(arg.encode()) + b"\n" for arg in args)
        response = subprocess.run(
            ["java", "-cp", classpath, "akg.bridge.Host"],
            cwd=root,
            input=body,
            capture_output=True,
            check=True,
            timeout=30,
            env={
                k: os.environ[k]
                for k in ("PATH", "JAVA_HOME", "LANG", "LC_ALL")
                if k in os.environ
            },
        )
        return json.loads(response.stdout)

    return invoke


if __name__ == "__main__":
    import asyncio

    asyncio.run(serve(installed_host()))


def bind(_host, document):
    """Bind only the packaged single-tool registration in an isolated gateway."""
    root = Path(__file__).resolve().parent
    expected = json.loads((root / "gateway.json").read_bytes())
    contract = json.loads((root / "contract.json").read_bytes())
    if (
        any(document.get(k) != v for k, v in expected.items())
        or expected["tools"][0]["name"] != contract["tool"]["name"]
        or contract["binding"].get("mode") != "independent"
        or contract["binding"]["dependencies"]
        or contract["tool"]["inputSchema"]["required"]
    ):
        raise ValueError("independent tool registration mismatch")
    invoke = installed_host()

    async def preview():
        return dict(result=await invoke([]), revision=contract["revision"])

    return {expected["tools"][0]["execution"]["target"]: preview}
