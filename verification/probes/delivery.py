"""Package the single verified stdio preview without application or trial material."""

from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from akg.knowledge import digest
from workbench import selector_template as template
from workbench.selector_boundary import example
from . import client
from .fixture import check
from .selection import NAME, contract


def encode(value):
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    ).encode()


async def build(bundle, proof, destination):
    """Only called with this process's own completed fixture build."""
    content = bundle.read_bytes()
    revision = proof["revision"]
    # The importable file and the one independently exercised via stdio must
    # be byte-identical. Only use the fixed source from this build.
    module = Path(__file__).with_name(template.MODULE).read_bytes()
    module_sha = sha256(module).hexdigest()
    metadata = proof["proof"]
    check(
        sha256(content).hexdigest() == proof["archive"]
        and proof["contract"] == contract(revision)
        and metadata["authorized"] is False
        and metadata["schema"] == template.SCHEMA
        and metadata["code"][template.MODULE] == module_sha
        and digest(metadata) == revision,
        "changed preview or contract",
    )
    demo = example(NAME, revision)
    async with client.connect(bundle, proof["archive"]) as (session, current):
        check(current == revision, "stale preview")
        result = await session.call_tool(**demo["params"])
        check(
            not result.isError
            and result.structuredContent == demo["structuredContent"],
            "public example differs from the isolated tool",
        )
    files = {
        template.MODULE: module,
        "line-selector.pyz": content,
        "tool.json": encode(proof["contract"]),
        "example.json": encode(demo),
        "README.md": Path(__file__).with_name("PREVIEW.md").read_bytes(),
    }
    files["SHA256SUMS"] = "".join(
        f"{sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items())
    ).encode()
    with destination.open("xb") as output, ZipFile(output, "w") as z:
        for name, data in sorted(files.items()):
            z.writestr(ZipInfo(name), data)
    return dict(
        sha256=sha256(destination.read_bytes()).hexdigest(),
        example=sha256(files["example.json"]).hexdigest(),
        module=module_sha,
        revision=revision,
        published=False,
        production_authorized=False,
    )
