import json
from pathlib import Path
from unittest import TestCase

from akg.compare import compare
from verification.synthetic import classify

ROOT = Path(__file__).resolve().parents[1] / "verification"


class DrillTests(TestCase):
    def setUp(self):
        self.raw = json.loads((ROOT / "input.json").read_text())
        self.reference = json.loads((ROOT / "reference.json").read_text())

    def test_recompute_from_raw_and_block_non_fixture(self):
        result = compare(self.reference, classify(self.raw))
        self.assertEqual(result["status"], "sample_match")
        self.assertFalse(result["executable"])
        self.raw["scope"]["application"] = "another"
        with self.assertRaises(ValueError):
            classify(self.raw)

    def test_boundaries_and_missing_endpoint(self):
        row = self.raw["rows"][0]
        row["valid_from"] = self.raw["scope"]["business_date"]
        self.assertEqual(classify(self.raw)["rows"][0]["decision"], "include")
        row["valid_from"] = "2025-01-01"
        row["valid_to"] = self.raw["scope"]["business_date"]
        self.assertEqual(classify(self.raw)["rows"][0]["decision"], "exclude")
        row["sender"] = None
        self.assertEqual(
            compare(self.reference, classify(self.raw))["status"], "inconclusive"
        )
