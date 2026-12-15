"""S07 controls use only the checked-in synthetic fixture and independent reference."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from akg.knowledge import digest
from analyzer.discover import identify
from analyzer.receive import unpack
from analyzer.s07_intake import assess
from .s07_fixture import BASE, exercise


class IntakeTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = exercise()

    def setUp(self):
        raw, sdk, self.report, self.meta, self.left, self.right = deepcopy(self.fixture)
        self.app = unpack(raw)
        self.sdk = unpack(sdk)
        self.sha, self.sdk_sha = (sha256(value).hexdigest() for value in (raw, sdk))

    def check(self):
        return assess(
            self.app,
            self.sdk,
            self.sha,
            self.sdk_sha,
            "synthetic",
            self.report,
            self.meta,
            self.left,
            self.right,
        )

    def test_match_preserves_evidence_boundaries(self):
        result = self.check()
        self.assertEqual(result["trace"]["direct_sites"], 2)
        self.assertEqual(result["trace"]["anchors"], 2)
        self.assertEqual(result["gaps"], [])
        self.assertEqual(result["status"], "sample_match")
        self.assertEqual(result["trace"]["report"], digest(self.report))
        for field in (
            "authenticity_verified",
            "permission_equivalence_verified",
            "holdout_tested",
            "production_verified",
            "executable",
        ):
            self.assertIs(result[field], False)
        for private in ("X1", "demo/", "fixture-reader", "2026-01-", "synthetic-A-B"):
            self.assertNotIn(private, json.dumps(result))

    def test_two_matching_snapshots_can_describe_the_wrong_deployment(self):
        deps = self.meta["artifacts"]
        for key, bad in (
            ("artifacts", [deps[0], deps[2], deps[1]]),
            ("artifacts", deps[:-1]),
            ("artifacts", ["0" * 64, *deps[1:]]),
            ("sdk_artifacts", ["0" * 64]),
            ("sdk_origin", "site_candidate"),
            ("config_ref", "pending"),
            ("config_ref", " N/A "),
            ("view_ref", ""),
            ("access_ref", None),
            ("definition_ref", "?"),
        ):
            with self.subTest(key=key):
                good = self.meta[key]
                self.meta[key] = bad
                result = self.check()
                self.assertEqual(result["comparison"]["status"], "sample_match")
                self.assertEqual(result["status"], "inconclusive")
                self.assertEqual(result["gaps"], [key])
                self.meta[key] = good
        for key in self.meta["scope"]:
            with self.subTest(key=key):
                good = self.meta["scope"][key]
                self.meta["scope"][key] = (
                    "2026-01-02" if key == "business_date" else "elsewhere"
                )
                self.assertIn("scope_" + key, self.check()["gaps"])
                self.meta["scope"][key] = good

    def test_business_day_is_distinct_from_generation_time(self):
        self.meta["effective_until"] = "2026-01-02"
        self.assertEqual(self.check()["status"], "sample_match")
        self.meta["effective_until"] = "2026-01-01"
        self.assertIn("deployment_window", self.check()["gaps"])
        self.meta["effective_until"] = "2026-02-30"
        self.assertIn("deployment_window", self.check()["gaps"])
        self.meta["effective_until"] = "2026-01-03"
        for side in ("reference", "candidate"):
            for field in (
                "role",
                "region",
                "row_scope",
                "view_revision",
                "generated_at",
            ):
                with self.subTest(side=side, field=field):
                    good = self.meta[side][field]
                    self.meta[side][field] = (
                        "2026-01-01T04:00:00" if field == "generated_at" else "other"
                    )
                    self.assertEqual(self.check()["gaps"], [side + "_" + field])
                    self.meta[side][field] = good

    def test_holdout_must_be_separate_metadata_only(self):
        reserve = self.meta["holdout"]
        reserve["business_date"] = self.left["scope"]["business_date"]
        self.assertIn("holdout", self.check()["gaps"])
        reserve["region"] += " "
        self.assertIn("holdout", self.check()["gaps"])
        reserve["region"] = "other"
        self.assertEqual(self.check()["gaps"], [])
        reserve["rows"] = []
        self.assertIn("holdout", self.check()["gaps"])
        del reserve["rows"]
        reserve["reservation_ref"] = self.left["evidence_ref"]
        self.assertIn("holdout", self.check()["gaps"])
        reserve["reservation_ref"] += " "
        self.assertIn("holdout", self.check()["gaps"])
        del self.meta["holdout"]
        self.assertIn("holdout", self.check()["gaps"])

    def test_replay_does_not_trust_supplied_sites_or_widen_a_partial_report(self):
        self.meta["sites"][0]["offset"] += 1
        self.assertEqual(self.check()["gaps"], ["call_sites"])
        self.meta["sites"].pop(0)
        self.assertEqual(self.check()["gaps"], ["call_sites"])
        self.report = identify(self.app, [self.meta["sites"][0]["callee"]], ["demo/"])
        self.report["package_sha256"] = self.sha
        self.meta["report"] = digest(self.report)
        self.assertEqual(self.report["gaps"], [])
        self.assertEqual(self.check()["gaps"], ["unreviewed_sources"])
        self.report["calls"][0]["offset"] += 2
        self.meta["report"] = digest(self.report)
        self.assertIn("report_replay", self.check()["gaps"])
        self.meta["entry"] = "demo/Other.value:()I"
        self.assertIn("entry_not_reached", self.check()["gaps"])

    def test_wrong_sdk_or_incomplete_coverage(self):
        del self.sdk[2][self.meta["sites"][1]["callee"]]
        self.assertEqual(self.check()["gaps"], ["sdk_declaration"])
        self.sdk[4].append(dict(kind="skipped_entry", artifact=0, entry="nested.jar"))
        self.assertIn("sdk_coverage", self.check()["gaps"])
        self.app[4].append(
            dict(kind="dynamic_site", caller=self.meta["entry"], offset=6)
        )
        self.assertIn("application_coverage", self.check()["gaps"])

    def test_difference_and_comparison_blockers_are_kept_separate(self):
        self.right = json.loads((BASE / "changed.json").read_text())
        result = self.check()
        self.assertEqual(result["comparison"]["status"], "different")
        self.assertEqual(result["gaps"], ["candidate_snapshot"])
        self.assertEqual(result["status"], "inconclusive")
        self.meta["candidate"]["sha256"] = digest(self.right)
        result = self.check()
        self.assertEqual(result["status"], "different")
        self.assertEqual(result["comparison"]["differences"], 3)
        self.right["evidence_ref"] = self.left["evidence_ref"]
        self.meta["candidate"]["sha256"] = digest(self.right)
        result = self.check()
        self.assertEqual(result["gaps"], [])
        self.assertEqual(result["comparison"]["blockers"], ["same_evidence"])
        self.assertEqual(result["status"], "inconclusive")

    def test_cli_checks_registration_bytes_and_does_not_echo_identifiers(self):
        with TemporaryDirectory() as tmp:
            args = [
                sys.executable,
                "-m",
                "analyzer.s07_intake",
                "--sha",
                self.sha,
                "--sdk-sha",
                self.sdk_sha,
                "--sdk-origin",
                "synthetic",
            ]
            for name, data in zip(
                (
                    "package",
                    "sdk-package",
                    "report",
                    "manifest",
                    "reference",
                    "candidate",
                ),
                self.fixture,
                strict=True,
            ):
                path = Path(tmp) / name
                path.write_bytes(
                    data if isinstance(data, bytes) else json.dumps(data).encode()
                )
                args.extend(["--" + name, str(path)])
            path = Path(tmp) / "manifest"
            args.extend(["--manifest-sha", sha256(path.read_bytes()).hexdigest()])
            good = subprocess.run(args, text=True, capture_output=True)
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertEqual(json.loads(good.stdout)["status"], "sample_match")
            path.write_bytes(path.read_bytes() + b"\n")
            bad = subprocess.run(args, text=True, capture_output=True)
            self.assertEqual(bad.returncode, 2)
            self.assertEqual(bad.stdout, "")
            self.assertNotIn(tmp, bad.stderr)
            path.write_bytes(b'{"role":"confidential","role":"repeat"}')
            args[-1] = sha256(path.read_bytes()).hexdigest()
            invalid = subprocess.run(args, text=True, capture_output=True)
            self.assertEqual(invalid.returncode, 2)
            self.assertNotIn("confidential", invalid.stderr)
