"""Compare a pinned SDK proxy with a separate MCP consumer, never open a bus connection."""

import asyncio
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = Path(__file__).resolve().parent
KEYS = (
    "sg_dev_id",
    "meas_type",
    "data_source_id",
    "start_time_ms",
    "end_time_ms",
    "data_type",
    "interval",
    "time_space",
)
SITE = (
    "ce7f6cc22ae74db35fdfba2cd14b66519f9cd6183848668b08e82fbd3de61b9e",
    "e123e07d7b8c227ff9fdffee3b848075dfb86a05d63f22d748baf3649bc9ad61",
)


def digest(value):
    return sha256(
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def site_cases(folder):
    for name, expected in zip("ab", SITE, strict=True):
        params = json.loads((folder / f"case-{name}-params.json").read_bytes())
        remote = json.loads((folder / f"java-{name}.json").read_bytes())
        direct = (folder / f"direct-{name}.json").read_text()
        token = "{isIs_success=true, getErr_info=null}"
        assert direct.count(token) == 1
        native = json.loads(direct.replace(token, "null"))
        raw = native["ret_body"]
        assert sha256(raw.encode()).hexdigest() == native["raw_sha256"]
        # Strictly recognize the one non-JSON, Fastjson object-key encoding in these receipts.
        body, n = re.subn(
            r'("result"\s*:\s*\{)\s*(\{"sgDevId"\s*:\s*"[^"\\]*"\})\s*:',
            lambda m: m[1] + json.dumps(m[2]) + ":",
            raw,
        )
        assert n == 1
        decoded = json.loads(body)
        assert decoded["code"] == 200 and len(decoded["result"]) == 1
        ((key, rows),) = decoded["result"].items()
        actual = json.loads(key)["sgDevId"]
        assert actual == params["sg_dev_id"] and rows == []
        assert remote["ok"] and remote["completeness"] == "unknown"
        assert (
            digest(remote["payload_wire"])
            == remote["payload_canonical_sha256"]
            == expected
        )
        yield (
            "site-" + name,
            params,
            actual,
            len(rows),
            remote["payload_wire"],
            "unknown",
        )


def synthetic_cases(folder):
    sample = json.loads((folder / "success-measure.json").read_bytes())
    params = sample["params"]
    payload = sample["expected_response"]["payload"]
    assert (
        digest(payload)
        == "353c88ffb7697001ff2387632fc103224bd277d8d23c01ad5a05c4ec7da5eb11"
    )
    yield "synthetic", params, params["sg_dev_id"], 5, payload, "complete"


def reference(root, sdk, fastjson, params, actual, count):
    fields = [str(params[k]) for k in KEYS] + [actual, str(count)]
    assert all(v and "\n" not in v and "\r" not in v for v in fields)
    cp = os.pathsep.join(
        map(str, [root / "reference", *sorted(root.glob("goas-*.jar")), sdk, fastjson])
    )
    result = subprocess.run(
        ["java", "-cp", cp, "trial.Reference"],
        input="\n".join(fields) + "\n",
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    return int(result.stdout)


async def check(root, sdk, fastjson, client, provider, cases):
    if not __debug__:
        raise RuntimeError("enable assertions")
    for file, expected in [
        (sdk, "c0b056c73ed999c60660aafb1ab8cb35578c297bd1109ee3700f8dbc8c7d5a84"),
        (fastjson, "a8d60b43d571da6b5284e1aa809d4a8950c0eb00fc6056d58cb2ed0de96b6b62"),
        (client, "75b0db59b95a5893d802347b0a65e3ba79eef885333f6de668ffaa0086e4cc89"),
    ]:
        assert sha256(file.read_bytes()).hexdigest() == expected
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        descriptor = json.loads((root / "descriptor.json").read_bytes())
        pin = descriptor.pop("descriptor_sha256")
        assert (
            digest(descriptor)
            == pin
            == "e2ad4f3e02789403070f10633b1edfe1c2d0d7b38697c065289e51b978135a1f"
        )
        operation = dict(
            operation_id=descriptor["operation_id"],
            operation_revision=descriptor["revision"],
        )
        shutil.copyfile(root / "descriptor.json", folder / "descriptor.json")
        shutil.copytree(root / "independent", folder / "independent")
        shutil.copyfile(client, folder / "client.jar")
        shutil.copyfile(provider, folder / "provider.py")
        shutil.copyfile(HERE / "consumer.py", folder / "consumer.py")
        tool = dict(
            name="goas_window_observation",
            description="Isolated receipt replay. Count returned records, including duplicates. No coverage inference.",
            inputSchema=dict(
                type="object", properties={}, required=[], additionalProperties=False
            ),
        )
        revision = digest(
            [
                tool,
                *[
                    sha256(p.read_bytes()).hexdigest()
                    for p in sorted(folder.rglob("*"))
                    if p.is_file()
                ],
            ]
        )
        (folder / "contract.json").write_text(
            json.dumps(dict(tool=tool, revision=revision, production_authorized=False))
        )
        child = StdioServerParameters(
            command=sys.executable, args=["-I", "consumer.py"], cwd=temp
        )
        async with (
            stdio_client(child) as (read, write),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            (selected,) = (await session.list_tools()).tools
            assert selected.name == tool["name"]
            assert (await session.call_tool(selected.name, {"id": "other"})).isError
            for label, params, actual, count, payload, status in cases:
                expected = reference(root, sdk, fastjson, params, actual, count)
                assert expected == count
                receipt = folder / "observation.json"

                def bind(identity, body):
                    request = dict(params, sg_dev_id=identity)
                    receipt.write_text(json.dumps(request))
                    key = digest(dict(operation, params=request))
                    response = dict(
                        operation,
                        execution_mode="replay",
                        payload=body,
                        source_status="ok_empty" if not count else "ok",
                        completeness=status,
                        completeness_reason="no_completeness_signal"
                        if status == "unknown"
                        else "matched_complete_signal:completeness_hint",
                        usage=dict(
                            source_calls=0,
                            response_bytes=0,
                            queue_ms=0,
                            source_ms=0,
                            total_ms=0,
                        ),
                        evidence_ref="replay://goas-window/" + label,
                    )
                    entry = dict(kind="response", case_id=label, response=response)
                    (folder / "store.json").write_text(
                        json.dumps(
                            dict(
                                operation,
                                schema_version="1.0",
                                descriptor_sha256=pin,
                                entries={key: entry},
                            )
                        )
                    )

                bind(params["sg_dev_id"], payload)
                result = await session.call_tool(selected.name, {})
                assert not result.isError and result.structuredContent == dict(
                    result=dict(returned_records=expected, completeness=status),
                    revision=revision,
                )
                receipt.write_text(json.dumps(dict(params, sg_dev_id="other")))
                assert (await session.call_tool(selected.name, {})).isError
                bind("different-object", payload)
                assert (await session.call_tool(selected.name, {})).isError
                bind(actual, dict(type="typed_map_entries", entries=[]))
                assert (await session.call_tool(selected.name, {})).isError
                print(
                    label,
                    "records",
                    count,
                    "completeness",
                    status,
                    "mismatch and missing rejected",
                    revision[:12],
                )


if __name__ == "__main__":
    root, sdk, fastjson, client, provider, fixtures = map(Path, sys.argv[1:7])
    cases = (
        site_cases(fixtures)
        if sys.argv[7:] == ["--site"]
        else synthetic_cases(fixtures)
    )
    asyncio.run(check(root, sdk, fastjson, client, provider, cases))
