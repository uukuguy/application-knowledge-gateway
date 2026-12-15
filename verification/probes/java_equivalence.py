"""Compile only the pinned synthetic GOAS target. Compare actual MCP calls and Java bus reads."""

import asyncio
from base64 import b64decode
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from workbench.conversion import convert
from workbench.drafts import Drafts
from workbench.graph import stored_graph
from .fixture import ENTRIES, Fixture, JAVA, key, state_eval, tool

REPORT = "91f0e9c568726752e46a18e23a62c19a56f4771c1c87946066acbe5ce1f95e0d"


def install(folder, env, data):
    with ZipFile(BytesIO(b64decode(data["archive"]))) as archive:
        if "BusinessProgram.java" in archive.namelist():
            for name in ("BusinessProgram.java", "gateway.json", "__init__.py"):
                (folder / name).write_bytes(archive.read(name))
        for name in ("Host.java", "Selected.java", "provider.py", "contract.json"):
            (folder / name).write_bytes(archive.read(name))
    doc = json.loads((folder / "contract.json").read_bytes())
    independent = doc["binding"].get("mode") == "independent"
    if independent:
        assert not doc["binding"]["dependencies"]
        for name, field in (
            ("BusinessProgram.java", "source_sha256"),
            ("Selected.java", "adapter_sha256"),
        ):
            assert (
                sha256((folder / name).read_bytes()).hexdigest()
                == doc["program"][field]
            )
        core = folder / "core"
        core.mkdir()
        tool(
            [
                "javac",
                "--release",
                "8",
                "-proc:none",
                "-cp",
                core,
                "-d",
                core,
                folder / "BusinessProgram.java",
                JAVA / "ProgramReplay.java",
            ]
        )
        assert "goas." not in (folder / "Selected.java").read_text()
    else:
        (folder / "lib").mkdir()
    for dep in doc["binding"]["dependencies"]:
        (path,) = [p for p in env.paths.values() if p.name == dep["name"]]
        assert sha256(path.read_bytes()).hexdigest() == dep["sha256"]
        shutil.copyfile(path, folder / "lib" / path.name)
    (folder / "sdk").mkdir()
    with ZipFile(folder / "sdk" / "synthetic.jar", "x") as sdk:
        for root in ("com", "dcloud"):
            for c in (env.plain / root).rglob("*.class"):
                sdk.write(c, c.relative_to(env.plain))
    tool(
        [
            "javac",
            "--release",
            "8",
            "-proc:none",
            "-cp",
            ("" if independent else str(folder / "lib/*") + ":")
            + str(folder / "sdk/*"),
            "-d",
            folder / "classes",
            folder / "Host.java",
            *([folder / "BusinessProgram.java"] if independent else []),
            folder / "Selected.java",
            *([JAVA / "BusBinding.java"] if doc["binding"]["anchors"] else []),
        ]
    )
    if independent:
        assert not (folder / "lib").exists()
        assert all(
            b"goas/" not in f.read_bytes()
            for f in (folder / "classes").rglob("*.class")
        )
    return doc


def normalized(name, value):
    if name == "demand":
        import struct

        return ",".join(
            k + "=" + format(int.from_bytes(struct.pack(">d", v), "big"), "x")
            for k, v in value.items()
        )
    if isinstance(value, dict):
        return "{" + ", ".join(k + "=" + v for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(value) + "]"
    return str(value)


class ProgramMismatch(ValueError):
    """The standalone operation returned a different result."""


class ReadMismatch(ValueError):
    """The installed adapter changed the observed reads."""


def verify_program(folder, doc, batch, original, salt):
    inputs = {r["input"]: r for r in doc["binding"]["reads"]}
    payload = "".join(batch[r["key"]] + "\n" for r in inputs.values())
    lines = (
        tool(
            ["java", "-cp", folder / "core", "akg.bridge.ProgramReplay"],
            payload.encode(),
        )
        .decode()
        .splitlines()
    )
    status, value = lines.pop().split(" ", 1)
    reads = []
    for slot in lines:
        r = inputs[slot]
        k = r["key"]
        reads.append(["read", r["method"], k, key(salt, k), key(salt, batch[k])])
    assert reads == [r for r in original if r[0] == "read"]
    assert status == original[-1][0]
    if status == "done":
        if original[-1] != ["done", key(salt, value)]:
            raise ProgramMismatch
    else:
        category = {
            "java.lang.NumberFormatException": "number",
            "java.lang.ArrayIndexOutOfBoundsException": "index",
            "java.lang.IllegalStateException": "guard",
            "java.lang.NullPointerException": "null",
        }[value]
        assert original[-1] == ["error", category]


async def verify(folder, env, doc):
    (name,) = [n for n, v in ENTRIES.items() if v == doc["binding"]["entry"]]
    cases = [(dict(), dict(channels=(5, "A", "B"), circuits=(500,)).get(name, ()))]
    if name == "risk":
        cases.extend(
            [
                ({"energy": "10,5,2", "limit": "0,60"}, ()),
                ({"lines": "L1,500,1;L2,220,2", "energy": "1,2,3"}, ()),
            ]
        )
    if name == "heavy":
        cases.extend([({"ratings": "L1,0"}, ()), ({"lines": "L1,500,89"}, ())])
    if doc["binding"].get("mode") == "independent":
        cases.extend(
            {
                "balance": [
                    ({"energy": "1,2,3"}, ()),
                    ({"energy": "1,,3", "backup": "8"}, ()),
                    ({"energy": "1,2"}, ()),
                ],
                "margin": [({"limit": ",77"}, ()), ({"limit": "bad,8"}, ())],
                "flow": [
                    ({"lines": "L1,1,5;L1,2,7;L2,1,6"}, ()),
                    ({"members": "other,1"}, ()),
                ],
                "heavy": [
                    ({"lines": "A,1,-90;A,2,91", "ratings": "A,200;A,100"}, ()),
                    ({"ratings": ""}, ()),
                    ({"lines": "A,1,9223372036854775807", "ratings": "A,1"}, ()),
                ],
            }[name]
        )
    if name == "circuits":
        cases.append(({}, (220,)))
    child = StdioServerParameters(
        command=sys.executable,
        args=["-I", str(folder / "provider.py")],
        cwd=str(folder),
    )
    trace = folder / "calls.txt"
    async with (
        stdio_client(child) as (read, write),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        (selected,) = (await session.list_tools()).tools
        assert selected.name == doc["tool"]["name"]
        assert (
            await session.call_tool(selected.name, {"method": "other"})
        ).isError and not trace.exists()
        total = 0
        for overrides, args in cases:
            batch = dict(state_eval.FIXTURE, **overrides)
            (folder / "sample.properties").write_text(
                "".join(f"{k}={v}\n" for k, v in batch.items())
            )
            trace.unlink(missing_ok=True)
            original, salt = env.invoke(name, batch, args, trace=False)
            if doc["binding"].get("mode") == "independent":
                verify_program(folder, doc, batch, original, salt)
            result = await session.call_tool(
                selected.name, {f"arg{i}": v for i, v in enumerate(args)}
            )
            reads = []
            for line in trace.read_text().splitlines():
                method, k, v = line.split("\t")
                reads.append(["read", method, k, key(salt, k), key(salt, v)])
            if reads != [r for r in original if r[0] == "read"]:
                raise ReadMismatch(name)
            total += len(reads)
            if original[-1][0] == "error":
                assert result.isError and not result.structuredContent
            else:
                assert (
                    not result.isError
                    and result.structuredContent["revision"] == doc["revision"]
                ), result
                assert original[-1] == [
                    "done",
                    key(salt, normalized(name, result.structuredContent["result"])),
                ], name
    print(name, len(cases), total, flush=True)
    return len(cases), total


async def static_check(folder, doc):
    assert doc["binding"]["entry"] == "goas/Rules.classify:(IZI)Ljava/lang/String;"
    child = StdioServerParameters(
        command=sys.executable,
        args=["-I", str(folder / "provider.py")],
        cwd=str(folder),
    )
    async with (
        stdio_client(child) as (read, write),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        (selected,) = (await session.list_tools()).tools
        for a, b, c, expected in [
            (-1, False, 0, "RED"),
            (0, True, 0, "AMBER"),
            (0, False, 5, "GREEN"),
        ]:
            reply = await session.call_tool(selected.name, dict(arg0=a, arg1=b, arg2=c))
            assert reply.structuredContent["result"] == expected
        assert (
            await session.call_tool(selected.name, dict(arg0=0, arg1=1, arg2=0))
        ).isError
        assert not (folder / "calls.txt").exists()
    return 3, 0


async def main():
    if not __debug__:
        raise RuntimeError("enable assertions")
    independent = "--independent" in sys.argv
    folder = Path(sys.argv[1]).resolve()
    assert (folder / "drafts.sqlite3").is_file()
    store = Drafts(folder)
    with closing(store.connect()) as db:
        graph = stored_graph(db)
    with TemporaryDirectory() as root:
        env = Fixture(Path(root))
        seen = set()
        cases = reads = operators = blocked = 0
        for n in graph["nodes"]:
            operator = (
                n.get("operator_kind") == "calculation" and n.get("report") == REPORT
            )
            if not operator and n.get("derived", {}).get("report") != REPORT:
                continue
            d = convert(store, dict(key=n["id"], action="design"))
            if independent and not d["independent"]:
                blocked += 1
                continue
            if operator:
                if d["java"].get("gap"):
                    print("gap", n["entry"])
                    blocked += 1
                    continue
                assert d["java"]["entry"] == n["entry"]
                operators += 1
            else:
                assert d["java"]["entry"] == n["derived"]["entry"]
                seen.add(d["java"]["entry"])
            data = convert(
                store,
                dict(
                    key=n["id"],
                    action="independent" if independent else "java",
                    confirmed=True,
                    base=d["base"],
                    design=d["design"],
                ),
            )
            with TemporaryDirectory() as tmp:
                doc = install(Path(tmp), env, data)
                c, r = (
                    await verify(Path(tmp), env, doc)
                    if doc["binding"]["anchors"]
                    else await static_check(Path(tmp), doc)
                )
                cases += c
                reads += r
        expected = (
            {ENTRIES[k] for k in ("heavy", "flow", "margin", "balance")}
            if independent
            else set(ENTRIES.values())
        )
        assert seen == expected
        print(
            "verified",
            len(seen),
            "units",
            operators,
            "operators",
            blocked,
            "gaps",
            cases,
            "cases",
            reads,
            "synthetic bus reads",
        )


if __name__ == "__main__":
    asyncio.run(main())
