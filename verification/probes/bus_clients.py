"""Verify a pinned synthetic release without loading adjacent projects into AKG."""

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from .bus_contract import check_samples, require

HERE = Path(__file__).parent
NAME = "acline-dev-measure-synthetic-v1"


def stage(bundle, pin, root):
    raw = (bundle / "manifest.json").read_bytes()
    require(sha256(raw).hexdigest() == pin, "unexpected P10 release manifest")
    manifest = json.loads(raw)
    require(
        manifest["maturity"] == "synthetic"
        and manifest["bundle_id"] == "bus-access-p10-v0.2.0",
        "expected v0.2.0 synthetic release",
    )
    for name, spec in manifest["files"].items():
        path = Path(name)
        require(
            not path.is_absolute() and ".." not in path.parts, "invalid release path"
        )
        data = (bundle / path).read_bytes()
        require(
            len(data) == spec["size_bytes"]
            and sha256(data).hexdigest() == spec["sha256"],
            "release file mismatch " + name,
        )
        (root / path).parent.mkdir(exist_ok=True, parents=True)
        (root / path).write_bytes(data)
    op, count = check_samples(root)
    require(
        op["operation_id"] == manifest["operation_id"]
        and op["revision"] == manifest["operation_revision"],
        "operation revision mismatch",
    )
    return count


def verify(root):
    env = {
        k: os.environ[k]
        for k in ("PATH", "JAVA_HOME", "LANG", "LC_ALL", "HOME")
        if k in os.environ
    }

    def run(args, payload="", environment=env):
        return subprocess.run(
            args,
            cwd=root,
            env=environment,
            text=True,
            input=payload,
            check=True,
            stdout=subprocess.PIPE,
            timeout=45,
        ).stdout

    descriptor = root / "descriptors" / (NAME + ".json")
    fixtures = root / "fixtures" / NAME
    args = [descriptor, fixtures / "replay-store.json"]
    cases = [
        json.loads((fixtures / (case + ".json")).read_bytes())
        for case in ("success-measure", "source-exception")
    ]
    requests = [c["params"] for c in cases] + [
        dict(cases[0]["params"], sg_dev_id="000000000099")
    ]
    payload = "".join(json.dumps(p) + "\n" for p in requests)
    jar = root / "artifacts/bus-access-client-0.2.0.jar"
    run(
        [
            "javac",
            "--release",
            "8",
            "-proc:none",
            "-cp",
            jar,
            "-d",
            root,
            HERE / "java/BusClientReplay.java",
        ]
    )
    py = root / "py/bin/python"
    run(["uv", "venv", "--offline", "--python", sys.executable, root / "py"])
    run(
        [
            "uv",
            "pip",
            "install",
            "--offline",
            "--no-deps",
            "--python",
            py,
            root / "artifacts/sgai_bus_access_client-0.2.0-py3-none-any.whl",
        ]
    )
    shutil.copyfile(HERE / "bus_client_replay.py", root / "consumer.py")

    def clients(extra, body, after_java=None):
        java = run(
            [
                "java",
                "-cp",
                os.pathsep.join((str(root), str(jar))),
                "BusClientReplay",
                *args,
                *extra,
            ],
            body,
        )
        if after_java is not None:
            after_java()
        python = run(
            [py, "-I", "consumer.py", *args, *extra], body, {"PATH": str(py.parent)}
        )
        results = [json.loads(line) for line in java.splitlines()]
        require(
            digest(results)
            == digest([json.loads(line) for line in python.splitlines()]),
            "different Java and Python results",
        )
        return results

    results = clients([], payload)
    success, failure, miss = results
    for case, result in zip(cases, results):
        require(
            digest(case["expected_wire_request"]) == digest(result["wire"]),
            "request changed",
        )
    expected = cases[0]["expected_response"]
    require(
        success["mode"] == "replay"
        and success["source_calls"] == 0
        and all(
            digest(success[k]) == digest(expected[k])
            for k in ("operation_revision", "source_status", "completeness", "payload")
        ),
        "response changed",
    )
    require(
        all(failure[k] == v for k, v in cases[1]["expected_error"].items()),
        "source error changed",
    )
    require(
        miss["category"] == "replay_miss" and "payload" not in miss,
        "missing replay was accepted",
    )
    print(
        "Java and Python match: success, source exception, replay miss. Payload",
        digest(success["payload"]),
    )

    if len(sys.argv) == 5:
        from .bus_mock import mock

        edges = json.loads((fixtures / "edge-cases.json").read_bytes())["cases"]
        all_cases = [*cases, *edges.values()]
        results = mock(
            root,
            descriptor,
            fixtures,
            [c["params"] for c in all_cases],
            Path(sys.argv[3]),
            sys.argv[4],
            run,
            env,
            clients,
        )
        for case, result in zip(all_cases, results, strict=True):
            label = case["case_id"]
            require(
                digest(result["wire"]) == digest(case["expected_wire_request"]), label
            )
            if "expected_error" in case:
                require(
                    "payload" not in result
                    and all(result[k] == v for k, v in case["expected_error"].items()),
                    label,
                )
            else:
                expected = case["expected_response"]
                require(
                    result.get("mode") == "remote"
                    and result["source_calls"] == 1
                    and all(
                        digest(result[k]) == digest(expected[k])
                        for k in (
                            "payload",
                            "operation_revision",
                            "source_status",
                            "completeness",
                        )
                    ),
                    label,
                )
            print(
                "shared mock", label, result.get("completeness", result.get("category"))
            )
        require(results[1] == failure, "mock and replay errors differ")
        print("Shared Java mock matches both clients", len(all_cases), "cases")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        print("checked JSON fixtures", stage(Path(sys.argv[1]), sys.argv[2], root))
        verify(root)
