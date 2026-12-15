"""Offline field scan, replay, grounded views and negative controls for ordered loops."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from akg.knowledge import digest
from analyzer import grounding, metrics, semantic
from analyzer.distill import screen
from analyzer.field import encode
from analyzer.logic import derive
from analyzer.reader_usage import usage
from analyzer.receive import unpack
from . import variants
from .fixture import Fixture


class OrderedRows(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        base = Fixture(folder).for_version(6)
        cls.legacy, _, _ = variants.scan(
            folder / "legacy", base, loops=True, legacy=True
        )
        cls.report, cls.catalog, cls.inputs = variants.scan(
            folder / "current", base, loops=True
        )
        cls.raw = (folder / "current/ordered.json").read_bytes()
        cls.payload = json.loads(cls.raw)["payload"]
        cls.entry = cls.report["units"][0]["entry"]

    def test_older_package_retains_gaps_and_newer_one_replays(self):
        self.assertNotIn("ordered_rows", self.legacy)
        self.assertEqual(len(self.legacy["units"]), 8)
        self.assertTrue(
            all(
                "gap" in self.legacy["returns"][u["entry"]]
                for u in self.legacy["units"]
            )
        )
        self.assertEqual(self.report["artifacts"], self.legacy["artifacts"])
        self.assertEqual(self.payload["schema"], "akg.field/8")
        self.assertEqual(len(self.payload["ordered_rows"]), 5)
        verified = derive(self.report, self.raw, self.report["package_sha256"])
        self.assertEqual(verified["source_check"], "replayed")
        self.assertFalse(verified["executable"])
        with self.assertRaises(ValueError):
            derive(self.report, self.raw, self.legacy["package_sha256"])
        result = screen(self.report, self.catalog, self.inputs)
        self.assertEqual(
            sorted(len(x["sources"]) for x in result["groups"]), [1, 1, 1, 2]
        )
        self.assertEqual(len(result["unselected"]), 3)
        self.assertFalse(result["executable"] or result["published"])
        self.assertTrue(all("loop" in p["evidence"] for p in result["candidates"]))

    def test_column_shapes_do_not_fill_in_legacy_gaps(self):
        self.assertFalse(usage(self.legacy)["readers"])
        current = usage(self.report)
        self.assertEqual(len(current["selector_shapes"]), 5)
        self.assertEqual(len(current["gaps"]), 3)
        self.assertEqual(len(current["readers"]), 1)
        self.assertEqual(
            {c["position"] for c in current["readers"][0]["columns"]}, {0, 1, 2, 3}
        )
        self.assertFalse(current["semantics_verified"])

    def test_changed_field_packet_is_not_trusted_even_with_updated_checksum(self):
        def change_call(p):
            next(
                site
                for site in p["sites"]
                if site["caller"] == self.entry
                and site["offset"] == p["ordered_rows"][self.entry]["insert"]
            )["callee"] = "java/util/Set.add:(Ljava/lang/Object;)Z"

        for mutation in (
            change_call,
            lambda p: p["ordered_rows"][self.entry].update(parameter=41),
            lambda p: p["ordered_rows"][self.entry].update(key=True),
            lambda p: p["ordered_rows"][self.entry].update(column=2),
            lambda p: p["ordered_rows"][self.entry].update(source=9),
            lambda p: p["ordered_rows"][self.entry].update(skip=61),
            lambda p: p["ordered_rows"][self.entry].update(result=72),
            lambda p: p["ordered_rows"][self.entry].update(unknown=True),
            lambda p: p.update(schema="akg.field/7"),
        ):
            data = deepcopy(self.payload)
            mutation(data)
            raw = encode(dict(payload=data, sha256=digest(data)))
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                unpack(raw)

    def test_report_must_match_branch_operand_and_path(self):
        for mutation in (
            lambda n: n["children"][1].update(op="ge"),
            lambda n: n["children"][1]["children"][1].update(value=False),
            lambda n: n["children"][2].update(value=3),
            lambda n: n["children"][0].update(path=[2, 0]),
            lambda n: n.update(offset=-1),
        ):
            report = deepcopy(self.report)
            mutation(report["returns"][self.entry]["root"]["children"][0])
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                screen(report, self.catalog, self.inputs)
        for key, value in (("unit", "MW"), ("name", "somethingElse")):
            inputs = deepcopy(self.inputs)
            source = next(s for s in inputs["rows"]["sources"] if s["key"] == "lines")
            source["columns"][1][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                screen(self.report, self.catalog, inputs)

    def test_masked_view_requires_same_version_read_roles(self):
        data = semantic.contextual_data(self.report, "", True)
        metrics.attach(self.report, self.catalog, self.inputs, data)
        grounding.prepare(self.report, data, self.catalog, self.inputs)
        rows = data["candidates"]
        self.assertEqual([c["allow_title"] for c in rows], [True] * 5 + [False] * 3)
        for candidate, label in zip(
            rows[:5], ["电压等级", "电压等级", "≥", "有功潮流", "备用标识"], strict=True
        ):
            formula = candidate["entry_evidence"]["formulas"][0]["formula"]
            self.assertIn(label, formula)
            self.assertIn("保留顺序和重复项", formula)
            self.assertNotIn("LoopFilters", formula)
        unbound = semantic.contextual_data(self.report, "", True)
        grounding.prepare(self.report, unbound, self.catalog, {})
        self.assertFalse(any(c["allow_title"] for c in unbound["candidates"]))
