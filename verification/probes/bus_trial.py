"""Exercise the independent national provider distribution. Only a synthetic transport."""

from copy import deepcopy
from hashlib import sha256
from importlib.metadata import distribution
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from epri_national_dispatch_bus.measurements import NationalMeasurements

from .bus_anchors import compare, offline_routes
from .bus_readback import (
    TABLES,
    Unverified,
    declaration,
    decode,
    millis,
    readback,
    signature,
)

ROOT = Path(__file__).resolve().parents[2]
ANCHORS = (ROOT / "verification/goas/anchors.txt").read_text().splitlines()
FINGERPRINT = "synthetic-national-v1"
METRIC, DEVICE, SOURCE = "EXAMPLE.METRIC", "EXAMPLE.OBJECT", "EXAMPLE.SOURCE"


def question(method):
    return dict(
        object_ids=[DEVICE],
        method=method,
        data_source_id=SOURCE,
        metric_id=METRIC,
        start_time="2021-02-07T00:00:00+08:00",
        end_time="2021-02-07T00:03:00+08:00",
        sample_minutes=1,
    )


def sample(method="GeneratorDevMeasure", change=None):
    """One table-scoped metadata lookup and at most one raw read on a fresh service."""
    intent = question(method)
    calls = []
    start, end = (millis(intent[k]) for k in ("start_time", "end_time"))
    rows = [
        {
            "time": t,
            "value": str(i - 2) + ".25",
            "isNull": 1,
            "collectTime": "2021-02-06 23:59:50",
        }
        for i, t in enumerate(range(start, end + 1, 60000))
    ]
    if change == "mixed":
        rows[1]["isNull"] = 0
        rows[2]["isNull"] = 7
    if change == "malformed":
        rows[2]["value"] = "not-a-number"
    if change == "hole":
        del rows[1]
    if change == "empty":
        rows.clear()
    if change == "duplicate":
        rows[1]["time"] = start
    if change == "outside":
        rows[1]["time"] = start - 60000
    identity = "EXAMPLE.WRONG" if change == "wrong_object" else DEVICE
    packet = dict(code=200, result={json.dumps(dict(sgDevId=identity)): rows})
    wire = dict(success=True, body=json.dumps(packet))
    if change == "denied":
        wire = dict(success=False)
    if change == "failed":
        wire["body"] = dict(code=500)

    def reply(request, timeout):
        calls.append(deepcopy(request))
        if len(calls) == 1:
            p = request["params"]
            if not (
                request["service"] == "dcloud.model.common.ConModel"
                and request["method"] == "getDataListBySQL"
                and request["query_class"] == "metadata"
                and p["tablenameeng"] == "SG_SYS_MEAS_B"
                and TABLES[method] in p["sql"]
                and METRIC in p["sql"]
            ):
                raise AssertionError("unexpected metadata request")
            values = [dict(MEAS_ID=METRIC, NAME_CHN="test", DESCR="synthetic")]
            return dict(
                success=True,
                body=dict(code=200, data=dict(count=len(values), values=values)),
            )
        if len(calls) != 2 or request["method"] != method or timeout <= 0:
            raise AssertionError("unexpected data request")
        return deepcopy(wire)

    with TemporaryDirectory() as root:
        backend = NationalMeasurements(reply, Path(root), FINGERPRINT)
        discovery = backend.discover()
        if calls or not declaration(signature(method), discovery):
            raise AssertionError("route was not declared")
        prepared = backend.prepare(**intent, max_source_calls=1)
        job = prepared["job_id"]
        status = backend.fetch(job, max_calls=1, background=False)
        if len(calls) != 2 or status["source_calls"] != 1:
            raise AssertionError("unexpected call count")
        if status["state"] != "succeeded":
            return status["state"]
        page = backend.read(job, limit=5)
        if len(calls) != 2:
            raise AssertionError("read should only access the stored page")
        return dict(
            schema="akg.national-read/1",
            scope="synthetic",
            anchor=signature(method),
            expected_fingerprint=FINGERPRINT,
            intent=intent,
            discovery=discovery,
            prepared=prepared,
            status=status,
            page=page,
            bridge_request=calls[1],
            bridge_response=wire,
        )


class BusTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.line = sample("AclineDevMeasure")
        cls.generator = sample()

    def test_release_and_scoped_routes(self):
        release = distribution("data-gateway")
        self.assertEqual(release.version, "1.1.0")
        self.assertTrue(
            json.loads(release.read_text("direct_url.json"))["url"].endswith(".whl")
        )
        discovery = self.generator["discovery"]
        self.assertEqual(
            [declaration(a, discovery) for a in ANCHORS],
            ["AclineDevMeasure", None, "GeneratorDevMeasure", None],
        )
        self.assertIn("PwrgridConMeasure", discovery["methods"])
        for wrong in (
            ANCHORS[0].replace("DevMeasureHis", "ConMeasureHis"),
            ANCHORS[0].replace("JSONObject;", "JSONArray;"),
            ANCHORS[0].replace("Request;", "Request;I"),
        ):
            self.assertIsNone(declaration(wrong, discovery))
        changed = deepcopy(discovery)
        changed["methods"]["AclineDevMeasure"]["model_table"] = TABLES[
            "GeneratorDevMeasure"
        ]
        self.assertIsNone(declaration(ANCHORS[0], changed))

    def test_sdk_overloads_class_conflicts_and_incomplete_scans(self):
        metadata, release = offline_routes()
        self.assertEqual(len(release), 64)
        anchor = ANCHORS[0]
        owner = anchor.split(".")[0]
        site = dict(callee=anchor, caller="a/B.d:()V", offset=5)
        app = ([], {}, {}, [site], [])
        sdk = (
            [dict(sha256="a" * 64)],
            {owner: dict(artifact=0, sha256="b" * 64)},
            {anchor: ["public", "abstract"]},
            [],
            [],
        )

        def assess(app=app, sdk=sdk):
            (entry,) = compare(app, sdk, metadata)["rows"]
            return entry

        entry = assess()
        self.assertTrue(
            entry["sdk_declaration"]
            and entry["service_method"]
            and entry["readback_supported"]
        )
        self.assertEqual(
            entry["sites"], [dict(caller=site["caller"], offset=site["offset"])]
        )
        overload = dict(site, callee=anchor.replace("Request;", "Request;I"))
        bad = assess((*app[:3], [overload], []))
        self.assertTrue(bad["service_method"])
        self.assertFalse(bad["readback_supported"] or bad["sdk_declaration"])
        for flags in (["static", "public"], ["private"]):
            self.assertFalse(
                assess(sdk=(*sdk[:2], {anchor: flags}, [], []))["readback_supported"]
            )
        self.assertFalse(
            assess(([], {owner: dict(sha256="c" * 64)}, *app[2:]))["readback_supported"]
        )
        self.assertFalse(
            assess((*app[:4], [dict(kind="duplicate_class", owner=owner)]))[
                "readback_supported"
            ]
        )
        self.assertFalse(
            assess(sdk=(*sdk[:4], [dict(kind="skipped_entry")]))["readback_supported"]
        )

    def test_direct_backend_to_raw_reply(self):
        for raw in (self.generator, self.line):
            proof = readback(raw)
            self.assertEqual(proof["coverage"], "verified_numeric_grid")
            self.assertEqual(proof["numeric"], dict(valid=3, invalid=0, unknown=0))
            self.assertEqual(proof["excluded_endpoints"], 1)
            self.assertIsNone(proof["unit"])
            self.assertEqual(proof["business_quality"], "unknown")
            self.assertFalse(
                proof["executable"]
                or proof["production_verified"]
                or proof["application_path_verified"]
                or proof["sdk_signature_verified"]
            )
            for private in [
                FINGERPRINT,
                METRIC,
                DEVICE,
                SOURCE,
                raw["prepared"]["job_id"],
                "2021-",
                "-2.25",
            ]:
                self.assertNotIn(private, json.dumps(proof))

    def test_coverage_is_not_inferred_from_job_success(self):
        for change, counts in [
            ("mixed", (1, 1, 1)),
            ("malformed", (2, 1, 0)),
            ("hole", (2, 0, 0)),
            ("empty", (0, 0, 0)),
        ]:
            with self.subTest(change=change):
                proof = readback(sample(change=change))
                self.assertEqual(tuple(proof["numeric"].values()), counts)
                self.assertEqual(
                    proof["coverage"],
                    "empty_unverified"
                    if change == "empty"
                    else "partial_or_unverified",
                )

    def test_transport_failures_never_retry(self):
        for change in ("duplicate", "outside", "wrong_object", "denied", "failed"):
            with self.subTest(change=change):
                self.assertEqual(sample(change=change), "failed")

    def test_cross_run_substitutions(self):
        for path, value in [
            (("prepared", "job_id"), "other"),
            (("status", "source_calls"), 2),
            (("prepared", "source_fingerprint"), "other"),
            (("status", "expected_point_count"), 2),
            (("status", "query", "metric_id"), "other"),
            (("page", "partial"), True),
            (("page", "next_cursor"), "continue"),
            (("page", "business_quality"), "valid"),
            (("page", "unit"), "MW"),
            (("page", "data_coverage"), "unknown"),
            (("bridge_request", "method"), "AclineDevMeasure"),
            (("bridge_request", "params", "dataType"), False),
            (("bridge_request", "params", "endTime"), 0),
            (("bridge_request", "params", "ids"), []),
            (("page", "points", 0, "time"), "2021-02-07T00:01:00+08:00"),
            (("page", "points", 1, "value"), "0"),
            (("page", "points", 2, "quality"), "unknown"),
            (("page", "points", 2, "source_metadata", "source_flag"), True),
            (("intent", "start_time"), "2021-02-07T00:00:00"),
            (("anchor",), ANCHORS[3]),
            (("bridge_response", "success"), False),
            (("status", "query", "metric_definitions_complete"), False),
        ]:
            with self.subTest(path=path):
                altered = deepcopy(self.generator)
                part = altered
                for k in path[:-1]:
                    part = part[k]
                part[path[-1]] = value
                with self.assertRaises(Unverified):
                    readback(altered)

    def test_portable_checker_detached_no_private_values(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "input.json"
            tool = Path(temp) / "check.py"
            tool.write_bytes(Path(__file__).with_name("bus_readback.py").read_bytes())

            def check(data, valid=True):
                path.write_bytes(data)
                path.chmod(0o600)
                sha = sha256(data).hexdigest() if valid else "0" * 64
                result = subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        "-S",
                        tool,
                        "--evidence",
                        path,
                        "--sha",
                        sha,
                    ],
                    cwd=temp,
                    timeout=5,
                    capture_output=True,
                )
                for text in (DEVICE, SOURCE, METRIC, FINGERPRINT):
                    self.assertNotIn(text.encode(), result.stdout + result.stderr)
                return result

            raw = json.dumps(self.line).encode()
            r = check(raw)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(decode(r.stdout), readback(self.line))
            for failure in (
                check(raw, False),
                check(b'{"a":1,"a":2}'),
                check(b'{"data":'),
                check(b" " * (2 * 1024 * 1024 + 1)),
            ):
                self.assertEqual(failure.returncode, 2)
                self.assertFalse(failure.stdout)


if __name__ == "__main__":
    unittest.main()
