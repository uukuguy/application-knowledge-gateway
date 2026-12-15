"""Offline replay, followed by an independent synthetic JVM / MCP comparison."""

import asyncio
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory, mkdtemp

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from akg.knowledge import digest
from analyzer.field import encode
from .capabilities import propose
from .guard import check


def discover(root):
    # Pin the same scan and masked first-round audit verified by goas-offline.
    report = json.loads((root / "goas/report.json").read_bytes())
    audit = json.loads((root / "model-comparison.json").read_bytes())["runs"]["8015"][
        "stages"
    ]["static"]
    check(
        digest(report)
        == "91f0e9c568726752e46a18e23a62c19a56f4771c1c87946066acbe5ce1f95e0d"
        and digest(audit)
        == "c3916fa166502c9786419e00f2c30e51fc96b50d6981c0ff7465b10972f3bb99",
        "unexpected scan or static review",
    )
    proposals = propose(report, (root / "goas/scan.json").read_bytes(), audit)
    # Remove evidence after replay, never modify or rescore the model verdict.
    from analyzer.logic import derive
    from verification.national.site_directory import inputs
    from .capabilities import compile_selection

    reads = inputs(report)["items"]
    units = derive(report)["units"]
    for i, draft in enumerate(proposals["drafts"]):
        if not draft["preview"]:
            continue
        ir = units[i]["logic"]
        sources = report["operand_sources"]
        check(not compile_selection(ir, sources, [], i), "missing source accepted")
        check(
            not compile_selection(ir, sources, reads + reads, i),
            "ambiguous source accepted",
        )
        check(
            not compile_selection(dict(ir, parameters=["I"]), sources, reads, i),
            "unknown parameter discarded",
        )
        check(
            compile_selection(ir, sources, list(reversed(reads)), i)
            == draft["preview"],
            "depends on read order",
        )
    return proposals


async def client(path, bound=True, negatives=False):
    child = StdioServerParameters(
        command=sys.executable,
        args=["-m", "verification.probes.capability_server", str(path)],
    )
    async with (
        stdio_client(child) as (read, write),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        listing = (await session.list_tools()).tools
        if not bound:
            check(not listing, "unbound tool advertised")
            return
        (tool,) = listing
        check(
            "合成" in tool.description
            and tool.annotations.readOnlyHint
            and tool.inputSchema
            == dict(type="object", properties={}, additionalProperties=False),
            "unexpected contract",
        )
        if negatives:
            for name, args in [
                (tool.name, {"threshold": 0}),
                (tool.name, {"time": "now"}),
                (tool.name, {"rows": []}),
                (tool.name + "0", {}),
            ]:
                check(
                    (await session.call_tool(name, args)).isError,
                    "unsupported request accepted",
                )
        response = await session.call_tool(tool.name, {})
        return tool, response


async def compare(draft):
    # The test oracle is introduced only after candidate selection and compilation.
    from .fixture import ENTRIES, Fixture, key

    (name,) = [n for n, v in ENTRIES.items() if v == draft["entry"]]
    samples = [
        ("mixed", "Z,110,-90;A,220,181;B,220,89;Z,110,99", "A,200;B,100;Z,100"),
        ("below", "C,110,-89", "C,100"),
        ("empty", "", ""),
        ("missing", "D,220,100", "E,100"),
        ("zero", "D,110,10", "D,0"),
        ("negative", "E,110,10", "E,-1"),
    ]
    results = {}
    with TemporaryDirectory() as folder:
        base = Path(folder)
        env = Fixture(base)
        path = base / "batch.json"
        path.write_bytes(encode(dict(draft=draft, batches=None)))
        await client(path, bound=False)
        path.write_bytes(encode(dict(draft=draft, batches={"lines": []})))
        await client(path, bound=False)
        for label, lines, ratings in samples:
            raw = dict(lines=lines, ratings=ratings)
            rows = {
                k: [s.split(",") for s in v.split(";") if s] for k, v in raw.items()
            }
            path.write_bytes(encode(dict(draft=draft, batches=rows)))
            tool, response = await client(path, negatives=label == "mixed")
            observed, salt = env.invoke(name, raw, trace=False)
            if response.isError:
                check(
                    observed[-1] == ["error", "guard"]
                    and not response.structuredContent,
                    "unexpected rejection",
                )
                results[label] = "guard"
            else:
                data = response.structuredContent
                check(
                    data["synthetic"] is True
                    and data["production_authorized"] is False,
                    "invalid mode",
                )
                value = "[" + ", ".join(data["ids"]) + "]"
                check(observed[-1] == ["done", key(salt, value)], "JVM result differs")
                results[label] = dict(count=len(data["ids"]))
        return dict(
            name=tool.name,
            description=tool.description,
            synthetic_jvm=results,
            denied=4,
            unbound_listed=0,
        )


if __name__ == "__main__":
    os.umask(0o077)
    root = Path(sys.argv[1]).resolve()
    proposals = discover(root)
    (draft,) = [d for d in proposals["drafts"] if d["preview"]]
    trial = asyncio.run(compare(draft))
    output = Path(mkdtemp(prefix="capabilities-", dir=root)) / "preview.json"
    result = dict(proposals=proposals, trial=trial)
    output.write_bytes(encode(result))
    print(len(proposals["drafts"]), "reviewed", trial, digest(result), output)
