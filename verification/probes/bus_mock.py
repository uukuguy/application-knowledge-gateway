"""Issue synthetic permissions only within a temporary mock service and wheel install."""

import json
import secrets
import subprocess
import sys
import time
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path


def issue():
    from data_gateway.bus_access_delegation import (
        DelegationScope,
        issue_delegation_token,
    )

    secret, op, requests = json.load(sys.stdin)
    sample = requests[0]
    scope = DelegationScope(
        delegation_id="akg-synthetic-demo",
        parent_execution_id="akg-check",
        user_id="offline-test",
        tool_id="akg-verification",
        tool_revision="synthetic.1",
        program_sha256=sha256(b"akg-synthetic-demo").hexdigest(),
        operation_id=op["operation_id"],
        operation_revision=op["revision"],
        descriptor_sha256=op["descriptor_sha256"],
        allowed_objects=tuple(p["sg_dev_id"] for p in requests),
        allowed_metrics=(sample["meas_type"],),
        allowed_data_sources=(sample["data_source_id"],),
        window_start_ms=sample["start_time_ms"],
        window_end_ms=sample["end_time_ms"],
        deadline_epoch_ms=int(time.time() * 1000) + 60000,
        max_calls=2 * len(requests),
    )
    print(issue_delegation_token(secret, scope))


def mock(root, descriptor, fixtures, requests, wheel, pin, run, env, clients):
    data = wheel.read_bytes()
    if sha256(data).hexdigest() != pin:
        raise ValueError("gateway wheel digest mismatch")
    target = root / wheel.name
    target.write_bytes(data)
    issuer = root / "issuer/bin/python"
    run(["uv", "venv", "--offline", "--python", sys.executable, root / "issuer"])
    run(["uv", "pip", "install", "--offline", "--no-deps", "--python", issuer, target])
    service, admin, secret = (secrets.token_hex(32) for _ in range(3))
    delegation = run(
        [issuer, "-I", Path(__file__).resolve()],
        json.dumps([secret, json.loads(descriptor.read_bytes()), requests]),
    ).strip()
    port = root / "mock.port"
    cmd = [
        "java",
        "-jar",
        root / "artifacts/bus-access-service-0.2.0.jar",
        "--bind",
        "127.0.0.1",
        "--port",
        "0",
        "--port-file",
        port,
        "--mode",
        "mock",
        "--descriptor",
        descriptor,
        "--fixtures",
        fixtures,
        "--service-token",
        service,
        "--admin-token",
        admin,
        "--delegation-secret",
        secret,
    ]
    proc = subprocess.Popen(cmd, env=env, cwd=root, stdout=subprocess.DEVNULL)
    try:
        for _ in range(100):
            if proc.poll() is not None:
                raise RuntimeError("mock failed during startup")
            if port.exists() and port.read_text().strip():
                break
            time.sleep(0.05)
        else:
            raise TimeoutError("mock not ready")
        body = (
            service
            + "\n"
            + delegation
            + "\n"
            + "".join(json.dumps(p) + "\n" for p in requests)
        )
        number = int(port.read_text())

        def check_calls(expected):
            conn = HTTPConnection("127.0.0.1", number, timeout=5)
            try:
                conn.request(
                    "GET",
                    "/v1/mock/stats",
                    headers={"Authorization": "Bearer " + admin},
                )
                response = conn.getresponse()
                if response.status != 200:
                    raise ValueError("mock statistics unavailable")
                actual = json.load(response)["source_call_count"]
                if actual != expected:
                    raise ValueError(
                        f"expected {expected} mock reads, observed {actual}"
                    )
                print("mock source_call_count", actual)
            finally:
                conn.close()

        check_calls(0)
        results = clients([str(number)], body, lambda: check_calls(len(requests)))
        check_calls(2 * len(requests))
        return results
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


if __name__ == "__main__":
    issue()
