"""Only synthetic rule definitions and inputs. No deployed systems involved."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from akg.knowledge import card, digest
from workbench.drafts import Conflict, Drafts, InvalidDraft, simulate, validate


def example():
    return {
        "knowledge": {**card()["knowledge"], "unit": "DEMO", "title": "合成规则"},
        "rules": [
            {
                "name": "停用",
                "source": "demo",
                "decision": "exclude",
                "conditions": [{"field": "status", "op": "eq", "value": "off"}],
            },
            {
                "name": "达到阈值",
                "source": "demo",
                "decision": "include",
                "conditions": [
                    {"field": "n", "op": "ge", "value": "10"},
                    {"field": "group", "op": "ne", "value": "B"},
                ],
            },
        ],
    }


def run(doc, cases):
    return simulate(
        {
            "document": doc,
            "cases": [{"input": row, "expected": decision} for row, decision in cases],
        }
    )


class DraftTests(TestCase):
    def test_trace_priority_changes_and_unresolved(self):
        doc = example()
        cases = [
            ({"status": "on", "n": 10, "group": "A"}, "include"),
            ({"status": "off", "n": 10, "group": "A"}, "exclude"),
            ({"n": 22, "group": "A"}, "unresolved"),
            ({"status": "on", "n": "oops", "group": "A"}, "unresolved"),
            ({"status": "on", "n": 9}, "unresolved"),
        ]
        first = run(doc, cases)
        self.assertFalse(first["executable"])
        self.assertEqual(first["revision"], digest(doc))
        self.assertTrue(all(item["passed"] for item in first["results"]))
        self.assertEqual(first["results"][2]["trace"], [{"rule": 1, "checks": [None]}])
        self.assertEqual(first["results"][4]["reason"], "无规则命中")
        doc["rules"].reverse()
        second = run(doc, cases)
        self.assertEqual(first["cases_digest"], second["cases_digest"])
        self.assertNotEqual(first["revision"], second["revision"])
        self.assertFalse(second["results"][1]["passed"])
        self.assertEqual(second["results"][1]["decision"], "include")

    def test_operators(self):
        doc = example()
        doc["rules"] = doc["rules"][:1]
        c = doc["rules"][0]["conditions"][0]
        for op, yes, no in (
            ("gt", 11, 10),
            ("ge", 10, 9),
            ("lt", 9, 10),
            ("le", 10, 11),
            ("eq", "10", "1"),
            ("ne", "1", "10"),
            ("missing", None, False),
            ("present", 0, ""),
        ):
            with self.subTest(op=op):
                c.update(op=op, value="10")
                report = run(
                    doc, [({"status": yes}, "exclude"), ({"status": no}, "unresolved")]
                )
                self.assertTrue(all(row["passed"] for row in report["results"]))

    def test_rejects_unsafe_or_incomplete_documents(self):
        doc = example()
        for key, value in (
            ("mode", "execute"),
            ("required_evidence", []),
            ("unit", " "),
            ("title", 123),
            ("evidence", [{}]),
            ("executable", True),
        ):
            with self.subTest(key=key), self.assertRaises(InvalidDraft):
                validate({**doc, "knowledge": {**doc["knowledge"], key: value}})
        for op in ("python", "fetch", "ge"):
            bad = deepcopy(doc)
            bad["rules"][0]["conditions"][0]["op"] = op
            with self.assertRaises(InvalidDraft):
                validate(bad)
        for row in ([], {"status": {}}, {"n": float("nan")}):
            with self.assertRaises(InvalidDraft):
                run(doc, [(row, "include")])
        with self.assertRaises(InvalidDraft):
            run(doc, [({}, "include")] * 101)
        with self.assertRaises(InvalidDraft):
            run({**doc, "rules": []}, [({}, "include")])

    def test_persistence_isolation_and_stale_write(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "local-dev"
            store = Drafts(path)
            doc = example()
            payload = {"id": None, "revision": None, "document": doc}
            initial = store.save(payload)
            self.assertFalse(initial["executable"])
            saved = Drafts(path).get(initial["id"])
            self.assertEqual(saved["document"], doc)
            self.assertEqual(store.path.stat().st_mode & 0o077, 0)
            self.assertEqual(Drafts(Path(root) / "dky3-dev").list(), [])
            saved["document"]["knowledge"]["title"] = "修订"
            updated = store.save(saved)
            self.assertNotEqual(updated["revision"], initial["revision"])
            with self.assertRaises(Conflict):
                store.save(saved)
            self.assertEqual(store.list()[0]["title"], "修订")
            self.assertIsNone(store.get("../private"))
            self.assertNotIn("document", store.list()[0])
