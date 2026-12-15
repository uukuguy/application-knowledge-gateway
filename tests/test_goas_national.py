"""Synthetic transport checks only. Never connect to a bus or load an SDK."""

from unittest import TestCase
from verification.national.goas_rows import project


def window():
    return dict(
        state=dict(
            state="succeeded",
            point_count=10,
            source_calls=1,
            business_quality="unknown",
            unit=None,
        ),
        rows=[
            dict(
                value=n,
                quality="valid",
                source_metadata=dict(
                    object_id="test",
                    data_source_id="test-source",
                    metric_id="00002001",
                    source_time_ms=n * 60000,
                    raw_value=n,
                    source_flag=1,
                ),
            )
            for n in range(10)
        ],
    )


class NationalGoasTests(TestCase):
    def test_transport_valid_is_not_business_ok(self):
        self.assertEqual(project(window()), ["G1,,unknown"] * 10)

    def test_changed_contract_requires_review(self):
        for key, value in (
            ("unit", "MW"),
            ("business_quality", "ok"),
            ("source_calls", 2),
            ("state", "failed"),
        ):
            receipt = window()
            receipt["state"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                project(receipt)

    def test_reject_mixed_series_and_missing_or_changed_points(self):
        for key, value in (
            ("object_id", "other"),
            ("data_source_id", "other"),
            ("metric_id", "other"),
            ("source_time_ms", 0),
            ("raw_value", 999),
            ("source_flag", 0),
        ):
            receipt = window()
            receipt["rows"][3]["source_metadata"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                project(receipt)
        receipt = window()
        receipt["rows"].pop()
        with self.assertRaises(ValueError):
            project(receipt)


class SiteRunTests(TestCase):
    def test_schema_keeps_grades_separate_from_axis_values(self):
        from verification.national.site_schema import response_format
        from analyzer.discovery_review import AXES, GRADES

        request = dict(items=[dict(id=4), dict(id=9)])
        for step in ("static", "supplement", "pairs", "boundaries", "adjudication"):
            spec = response_format(step, request)["json_schema"]["schema"]
            array = spec["properties"]["items"]
            self.assertEqual((array["minItems"], array["maxItems"]), (2, 2))
            fields = array["items"]["properties"]
            self.assertEqual(fields["id"]["enum"], [4, 9])
            if step in ("static", "supplement"):
                self.assertEqual(set(fields["grade"]["enum"]), GRADES)
                self.assertNotIn("部分", fields["grade"]["enum"])
                self.assertEqual(set(fields["axes"]["items"]["enum"]), AXES)
                self.assertEqual(fields["axes"]["minItems"], 6)

    def test_site_bundle_excludes_prior_results(self):
        from verification.national.package_site import sources

        files = set(sources())
        self.assertIn("verification/national/site_verify.py", {str(p) for p in files})
        self.assertFalse(
            any(
                "ground-truth" in p.parts
                or "build" in p.parts
                or p.suffix in {".jar", ".sqlite3", ".pem", ".key"}
                or p.name
                in {
                    "static.json",
                    "supplement.json",
                    "pairs.json",
                    "adjudication.json",
                    "boundaries.json",
                    "instances.json",
                }
                for p in files
            )
        )
