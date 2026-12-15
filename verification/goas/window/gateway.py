"""Disposable gateway + MCP client + P10 mock. Only released libraries and a fixed synthetic input."""

import asyncio
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory

from data_gateway.bus_access_binding import BusAccessBinding, bus_access_bound
from data_gateway.provider_access import ProviderGrant, access_scope
from data_gateway.server import create_server
from data_gateway.service import Gateway
from mcp.shared.memory import create_connected_server_and_client_session

NAME = "goas_window_observation"
OP = "acline-dev-measure-synthetic-v1"


def checked(path, expected):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError("artifact changed " + path.name)
    return raw


async def exercise(root, descriptor, params, port, service, secret, admin):
    def count():
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request(
                "GET", "/v1/mock/stats", headers={"Authorization": "Bearer " + admin}
            )
            r = conn.getresponse()
            assert r.status == 200
            return json.load(r)["source_call_count"]
        finally:
            conn.close()

    program = sha256(
        b"".join(
            p.read_bytes() for p in sorted((root / "independent").rglob("*.class"))
        )
    ).hexdigest()
    binding = BusAccessBinding(
        operation_id=descriptor["operation_id"],
        operation_revision=descriptor["revision"],
        descriptor_sha256=descriptor["descriptor_sha256"],
        program_sha256=program,
        tool_revision=program[:16],
        allowed_objects=(params["sg_dev_id"],),
        allowed_metrics=(params["meas_type"],),
        allowed_data_sources=(params["data_source_id"],),
        max_calls=1,
    )
    valid = True
    revoke = False

    @bus_access_bound(binding)
    async def adapter(bus_access, sg_dev_id: str):
        nonlocal valid
        if revoke:
            valid = False
        grant = bus_access.issue_delegation(
            window_start_ms=params["start_time_ms"],
            window_end_ms=params["end_time_ms"],
            allowed_objects=[sg_dev_id],
        )
        assert grant.service_url == f"http://127.0.0.1:{port}"
        body = (
            "\n".join(
                [
                    json.dumps(dict(params, sg_dev_id=sg_dev_id)),
                    str(port),
                    grant.service_token,
                    "window-" + grant.delegation_id,
                    grant.parent_execution_id,
                    grant.delegation_token,
                    str(grant.remaining_deadline_ms),
                ]
            )
            + "\n"
        )
        child = subprocess.run(
            ["java", "-cp", "independent:client.jar", "trial.Standalone", "--mock"],
            cwd=root,
            input=body,
            text=True,
            capture_output=True,
            check=True,
            timeout=15,
            env={"PATH": os.environ["PATH"]},
        )
        return dict(status="ok", data=json.loads(child.stdout))

    globals()[NAME] = adapter
    os.environ["DATA_GATEWAY_STATE_DIR"] = str(root / "state")
    spec = dict(
        name=NAME,
        description="GOAS synthetic returned record count",
        input_schema=dict(
            type="object",
            properties=dict(sg_dev_id=dict(type="string")),
            required=["sg_dev_id"],
            additionalProperties=False,
        ),
        output_schema=dict(type="object"),
        annotations=dict(readOnlyHint=True, destructiveHint=False, openWorldHint=False),
        environment_required=False,
        execution=dict(kind="local", target=__name__ + ":" + NAME),
    )
    contract = root / "window.json"
    contract.write_text(
        json.dumps(
            dict(
                contract_version=1,
                id="akg_window",
                title="GOAS window",
                description="Synthetic P10 test",
                provider="akg",
                version="0.2.0",
                metadata=dict(provider_id="akg"),
                tools=[spec],
            )
        )
    )
    connection = dict(
        url=f"http://127.0.0.1:{port}",
        service_token=service,
        delegation_secret=secret,
        descriptor_path=str(root / "descriptor.json"),
        compatibility_matrix_path=str(root / "compatibility-matrix.json"),
    )
    config = root / "config.json"
    config.write_text(
        json.dumps(
            dict(
                toolset_sources=[str(contract)],
                tool_connections={"national-bus-access": connection},
                limits={"cache_path": None},
            )
        )
    )
    server = create_server(Gateway.from_file(config))
    receipt = server.toolset_runtime.read_admission
    assert (
        not receipt["source_accessed"]
        and receipt["tools"][NAME]["status"] == "admitted"
        and count() == 0
    )
    with access_scope(ProviderGrant(frozenset({"akg"})), validate=lambda: valid):
        async with create_connected_server_and_client_session(server) as client:
            assert NAME in {t.name for t in (await client.list_tools()).tools}

            async def call(id):
                return await client.call_tool(NAME, {"sg_dev_id": id})

            good = (await call(params["sg_dev_id"])).structuredContent
            assert good["status"] == "ok" and good["data"] == dict(
                returned_records=5, completeness="complete"
            )
            proof = good["provenance"]["bus_access_delegation"]
            assert (
                proof["program_sha256"] == program
                and proof["descriptor_sha256"] == descriptor["descriptor_sha256"]
            )
            assert len(proof["delegations"]) == 1 and count() == 1
            assert all(
                s not in json.dumps(good) for s in (service, secret, "delegation_token")
            )
            bad = (await call("other")).structuredContent
            assert (
                bad["gaps"][0]["reason"] == "bus_access_scope_exceeded" and count() == 1
            )
            revoke = True
            denied = await call(params["sg_dev_id"])
            receipt = denied.structuredContent
            assert receipt["status"] != "ok"
            assert receipt["gaps"][0]["reason"] == "authorization_view_changed"
            assert "returned_records" not in json.dumps(receipt) and count() == 1
    print(
        "gateway MCP admitted, 5 records, one delegation, scope and revocation denied, mock reads 0/1/1/1"
    )


def main():
    if not __debug__:
        raise RuntimeError("enable assertions")
    os.umask(0o077)
    build, bundle = map(Path, sys.argv[1:])
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        manifest = json.loads(
            checked(
                bundle / "manifest.json",
                "9ec7c9b0feee4b8e1347c7a808e41eb1e4c890ace6604ab0ae8079948c1e9323",
            )
        )
        for name, spec in manifest["files"].items():
            target = root / name
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(checked(bundle / name, spec["sha256"]))
        for name in ("goas/LineCount.class", "trial/Standalone.class"):
            target = root / "independent" / name
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(build / "independent" / name, target)
        shutil.copyfile(
            root / "artifacts/bus-access-client-0.2.0.jar", root / "client.jar"
        )
        op = root / "descriptor.json"
        shutil.copyfile(root / "descriptors" / (OP + ".json"), op)
        fixtures = root / "fixtures" / OP
        params = json.loads((fixtures / "success-measure.json").read_bytes())["params"]
        service, secret, admin = (secrets.token_hex(32) for _ in range(3))
        port = root / "port"
        proc = subprocess.Popen(
            [
                "java",
                "-jar",
                "artifacts/bus-access-service-0.2.0.jar",
                "--mode",
                "mock",
                "--bind",
                "127.0.0.1",
                "--port",
                "0",
                "--port-file",
                port,
                "--descriptor",
                op,
                "--fixtures",
                fixtures,
                "--service-token",
                service,
                "--admin-token",
                admin,
                "--delegation-secret",
                secret,
            ],
            cwd=root,
            stdout=subprocess.DEVNULL,
            env={"PATH": os.environ["PATH"]},
        )
        try:
            for _ in range(100):
                if port.exists() and port.read_text().strip():
                    break
                time.sleep(0.05)
            asyncio.run(
                exercise(
                    root,
                    json.loads(op.read_bytes()),
                    params,
                    int(port.read_text()),
                    service,
                    secret,
                    admin,
                )
            )
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    main()
