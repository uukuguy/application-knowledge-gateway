"""Exercise a disposable GOAS installation, including two deliberately wrong builds."""

import asyncio
from base64 import b64decode
from contextlib import closing, contextmanager
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from workbench.conversion import convert
from workbench.drafts import Drafts
from workbench.graph import stored_graph
from workbench.java_conversion import export
from .fixture import ENTRIES, Fixture
from .java_equivalence import REPORT, install, ProgramMismatch, ReadMismatch
from .tool_rehearsal import Blocked, Rehearsal


@contextmanager
def rejected(reason):
    try:
        yield
    except Blocked:
        print("blocked", reason, flush=True)
    else:
        raise AssertionError(reason)


async def call(catalog, revision):
    folder = catalog.resolve(revision)
    (folder / "sample.properties").write_text(
        "lines=A,1,-90;B,1,89\nratings=A,100;B,100\n"
    )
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
        (item,) = (await session.list_tools()).tools
        catalog.resolve(revision)
        result = await session.call_tool(item.name, {})
        assert result.structuredContent == {"revision": revision, "result": ["A"]}


def select(store):
    with closing(store.connect()) as db:
        graph = stored_graph(db)
    (key,) = [
        n["id"]
        for n in graph["nodes"]
        if n.get("derived", {}).get("entry") == ENTRIES["heavy"]
        and n["derived"]["report"] == REPORT
    ]
    return key


async def main():
    if not __debug__:
        raise RuntimeError("enable assertions")
    store = Drafts(Path(sys.argv[1]).resolve())
    assert store.path.is_file()
    key = select(store)
    info = convert(store, dict(action="design", key=key))
    binding = info["independent"]
    assert binding["entry"] == ENTRIES["heavy"] and REPORT in info["sheet"]["source"]
    with TemporaryDirectory() as tmp, TemporaryDirectory() as fixture:
        root = Path(tmp)
        env = Fixture(Path(fixture))
        catalog = Rehearsal(root, binding["entry"])

        def build(data):
            with ZipFile(BytesIO(b64decode(data["archive"]))) as z:
                doc = json.loads(z.read("contract.json"))
            folder = root / doc["revision"]
            folder.mkdir()
            assert install(folder, env, data) == doc
            return folder, doc["components"]

        def project(design):
            return convert(
                store,
                dict(
                    action="independent",
                    confirmed=True,
                    key=key,
                    base=info["base"],
                    design=design,
                ),
            )

        first, baseline = build(project(info["design"]))
        a = first.name
        with rejected("unverified"):
            catalog.switch(a, expected=None)
        await catalog.verify(first, env)
        catalog.switch(a, expected=None)
        await call(catalog, a)

        fields = dict(info["design"], description="GOAS synthetic release rehearsal")
        second, updated = build(project(fields))
        b = second.name
        assert a != b and updated == baseline
        with rejected("old evidence for changed description"):
            catalog.switch(b, expected=a)
        await catalog.verify(second, env)
        with rejected("stale update"):
            catalog.switch(b, expected=None)
        catalog.switch(b, expected=a)
        # Reload the persisted active revision without relying on process state.
        catalog = Rehearsal(root, binding["entry"])
        await call(catalog, b)
        with rejected("unrelated tool entry"):
            Rehearsal(root, ENTRIES["margin"])
        target = second / "classes/akg/bridge/BusinessProgram.class"
        original = target.read_bytes()
        target.write_bytes(original + b" ")
        with rejected("active compiled program changed"):
            catalog.resolve(b)
        target.write_bytes(original)
        with rejected("inactive client revision"):
            catalog.resolve(a)

        for field, old, new, component in (
            ("code", "reference * 9L", "reference * 99L", "program"),
            ("adapter", "bus.AclineDevMeasure(", "bus.DclineDevMeasure(", "adapter"),
        ):
            # Negative controls exist only inside this pinned synthetic probe.
            assert old in binding[field]
            changed = dict(binding, **{field: binding[field].replace(old, new)})
            bad, parts = build(
                export(dict(info, independent=changed), info["design"], "independent")
            )
            assert {k for k in parts if parts[k] != baseline[k]} == {component}
            mismatch = ProgramMismatch if component == "program" else ReadMismatch
            try:
                await catalog.verify(bad, env)
            except* mismatch:
                print("blocked", component, "mismatch against original", flush=True)
            else:
                raise AssertionError("negative control accepted")
            with rejected(component + " has no valid evidence"):
                catalog.switch(bad.name, expected=b)
            assert catalog.resolve(b) == second

        for path in (
            first / "Selected.java",
            first / "classes/akg/bridge/Selected.class",
            first / "sdk/synthetic.jar",
            first / "provider.py",
            first / "gateway.json",
        ):
            data = path.read_bytes()
            path.write_bytes(data + b" ")
            with rejected("changed " + path.name):
                catalog.switch(a, expected=b)
            path.write_bytes(data)
        catalog.switch(a, expected=b)
        await call(catalog, a)
        catalog.revoke(b)
        with rejected("revoked rollback"):
            catalog.switch(b, expected=a)
        catalog.revoke(a)
        with rejected("revoked active"):
            catalog.resolve(a)
        with closing(sqlite3.connect(catalog.db)) as db:
            assert db.execute("SELECT count(*) FROM evidence").fetchone() == (2,)
            events = db.execute(
                "SELECT action,active FROM events ORDER BY seq"
            ).fetchall()
            assert events == [
                ("activate", a),
                ("activate", b),
                ("rollback", a),
                ("revoke", a),
                ("revoke", None),
            ]
        print("verified", a[:12], "->", b[:12], "->", a[:12], "-> offline")


if __name__ == "__main__":
    asyncio.run(main())
