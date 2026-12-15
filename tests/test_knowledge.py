import json
from copy import deepcopy
from pathlib import Path
from unittest import TestCase

from akg.compare import compare
from akg.knowledge import card

ROOT = Path(__file__).resolve().parents[1] / "verification"


class KnowledgeTests(TestCase):
    def setUp(self):
        self.a = json.loads((ROOT / "reference.json").read_text())
        self.b = deepcopy(self.a)
        self.b["evidence_ref"] = "synthetic/test"

    def test_knowledge_only(self):
        response = card()
        self.assertFalse(response["executable"])
        self.assertEqual(card("S07", response["revision"]), response)
        self.assertEqual(len(response["knowledge"]["candidates"]), 3)
        with self.assertRaisesRegex(ValueError, "knowledge_changed"):
            card("S07", "old")
        with self.assertRaisesRegex(ValueError, "unknown_unit"):
            card("../S07")

    def test_order_does_not_matter_and_match_cannot_promote(self):
        self.b["rows"].reverse()
        result = compare(self.a, self.b)
        self.assertEqual(result["status"], "sample_match")
        self.assertFalse(result["executable"])

    def test_equal_count_not_equal_inventory(self):
        result = compare(self.a, json.loads((ROOT / "changed.json").read_text()))
        self.assertEqual(result["status"], "different")
        self.assertEqual(
            [(d["id"], d["field"]) for d in result["differences"]],
            [("X1", "status"), ("X2", "membership"), ("X3", "membership")],
        )

    def test_scopes_cannot_be_mixed(self):
        for key in self.b["scope"]:
            other = deepcopy(self.b)
            other["scope"][key] = "unknown"
            self.assertIn(key, compare(self.a, other)["blockers"])
        self.b["scope"]["access_revision"] = "wider"
        self.assertEqual(compare(self.a, self.b)["status"], "inconclusive")

    def test_duplicate_identity_never_collapsed_into_match(self):
        self.b["rows"].append(self.b["rows"][0])
        result = compare(self.a, self.b)
        self.assertEqual(result["duplicates"]["candidate"], {"X1": 2})
        self.assertEqual(result["status"], "inconclusive")

    def test_empty_partial_unknown_and_same_evidence(self):
        self.assertIn("same_evidence", compare(self.a, self.a)["blockers"])
        self.b["complete"] = False
        self.assertIn("coverage", compare(self.a, self.b)["blockers"])
        self.b["complete"] = True
        for s in [self.a, self.b]:
            s["rows"][0]["valid_to"] = None
        self.assertEqual(compare(self.a, self.b)["status"], "inconclusive")
        self.a["rows"], self.b["rows"] = [], []
        self.assertIn("empty_sample", compare(self.a, self.b)["blockers"])

    def test_reference_padding_does_not_make_an_independent_source(self):
        self.b["evidence_ref"] = " " + self.a["evidence_ref"] + "\t"
        self.assertIn("same_evidence", compare(self.a, self.b)["blockers"])
        self.b["evidence_ref"] = " N/A "
        with self.assertRaisesRegex(ValueError, "invalid_evidence"):
            compare(self.a, self.b)

    def test_malformed_input(self):
        self.b["complete"] = "true"
        with self.assertRaisesRegex(ValueError, "coverage"):
            compare(self.a, self.b)

    def test_registration_is_knowledge_only(self):
        from akg.provider import registration, describe_application_knowledge

        tools = registration()["tools"]
        self.assertEqual([t["name"] for t in tools], ["describe_application_knowledge"])
        self.assertIn(card()["revision"], tools[0]["description"])
        self.assertEqual(
            describe_application_knowledge("S07", "0" * 64)["status"], "error"
        )

    def test_reject_stale_registration(self):
        from akg.provider import registration, bind

        document = registration()
        self.assertEqual(len(bind(None, document)), 1)
        document["version"] = "0.0.1"
        with self.assertRaisesRegex(ValueError, "installed version"):
            bind(None, document)
