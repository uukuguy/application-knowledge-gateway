"""Only synthetic inputs. No live catalog, model or workbench state."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import json

from analyzer import metrics, contextual as ctx
from analyzer.semantic import contextual_data
from workbench.drafts import Drafts
from workbench.explore import GraphReader
from .lineage import verify_import
from .verify import BUILD, ROOT


class MetricTests(TestCase):
    def setUp(self):
        self.report = json.loads((BUILD / "masked/keys.json").read_text())
        self.raw = json.loads((ROOT / "catalog.json").read_text())
        self.inputs = dict(
            rows=json.loads((ROOT / "row-contract.json").read_text()),
            dictionary=json.loads((ROOT / "metric-dictionary.json").read_text()),
        )

    def check_pair(self):
        return metrics.verify(self.report, self.raw, self.inputs)

    def test_independent_dictionary(self):
        (pair,) = self.check_pair()["pairs"]
        self.assertEqual(
            [pair[k]["code"] for k in "xy"], ["GOAS.ACTIVE_FLOW", "GOAS.RATED_POWER"]
        )
        self.assertEqual([pair[k]["unit"] for k in "xy"], ["MW", "MW"])
        self.assertFalse(self.check_pair()["executable"])
        for obj in self.raw["object_types"]:
            obj.get("field_labels", []).reverse()
        self.assertEqual(self.check_pair()["pairs"], [pair])

    def test_bad_inputs(self):
        baseline = deepcopy(self.inputs)
        for mutation, reason in [
            (lambda a, b, d: a["columns"].reverse(), "column order|join identity"),
            (
                lambda a, b, d: a["columns"].insert(1, a["columns"].pop()),
                "column order",
            ),
            (lambda a, b, d: b["columns"][1].update(unit="kW"), "unit"),
            (lambda a, b, d: d[-1].update(quantity="apparent_power"), "quantity"),
            (
                lambda a, b, d: b["columns"][0].update(identity="station"),
                "join identities",
            ),
            (lambda a, b, d: a.update(reader_sha256="0" * 64), "version"),
            (lambda a, b, d: b.update(anchor=a["anchor"]), "row contract"),
            (lambda a, b, d: d.pop(), "missing"),
            (lambda a, b, d: d.append(dict(d[-1], code="duplicate")), "ambiguous"),
            (lambda a, b, d: d[-1].update(field="有功潮流"), "catalog mismatch"),
        ]:
            with self.subTest(reason=reason):
                self.inputs = deepcopy(baseline)
                mutation(
                    *self.inputs["rows"]["sources"],
                    self.inputs["dictionary"]["metrics"],
                )
                with self.assertRaisesRegex(ValueError, reason):
                    self.check_pair()
        for unit, quantity in [("MVA", "apparent_power"), ("kW", "active_power")]:
            self.inputs = deepcopy(baseline)
            self.inputs["rows"]["sources"][-1]["columns"][1]["unit"] = unit
            self.inputs["dictionary"]["metrics"][-1].update(
                unit=unit, quantity=quantity
            )
            with self.assertRaisesRegex(ValueError, "incompatible operands"):
                self.check_pair()

    def test_wrong_column_and_missing_keys(self):
        self.report["operand_sources"][0]["x"]["column"] = 1
        with self.assertRaisesRegex(ValueError, "incompatible operands"):
            self.check_pair()
        self.report = json.loads((BUILD / "masked/logic.json").read_text())
        with self.assertRaisesRegex(ValueError, "allowed data key"):
            self.check_pair()

    def test_masked_request(self):
        data = contextual_data(self.report, "", True)
        metrics.attach(self.report, self.raw, self.inputs, data)
        seen = []
        for i, c in enumerate(data["candidates"]):
            request = ctx.context_for(
                data, ctx.paths(self.report), [i], ctx.project_catalog(self.raw), {}, {}
            )
            self.assertNotIn("goas/", json.dumps(request))
            if "synthetic_metric_pairs" in c:
                seen.append(self.report["units"][i]["entry"].split(":")[0])
                self.assertIn("GOAS.ACTIVE_FLOW", json.dumps(request))
            else:
                self.assertNotIn("GOAS.ACTIVE_FLOW", json.dumps(request))
        self.assertEqual(seen, ["goas/Analysis.heavy", "goas/Analysis.risk"])

    def test_install_is_scoped_immutable_and_read_only_for_drafts(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            verify_import(self.report, path)
            store = Drafts(path)
            original = store.list()
            reader = GraphReader(store)
            params = dict(scope="draft", kind="unit", query="GOAS.ACTIVE_FLOW")
            self.assertEqual(reader.read(params)["matches"]["total"], 0)
            result = self.check_pair()
            for _ in range(2):
                metrics.install(path, result)
            self.assertEqual(original, store.list())
            self.assertEqual(reader.read(params)["matches"]["total"], 2)
            edges = [e for e in reader.graph["edges"] if e.get("metrics")]
            self.assertEqual(len(edges), 4)
            mid = next(
                e["target"]
                for e in edges
                if e["metrics"][0]["code"] == "GOAS.ACTIVE_FLOW"
            )
            view = reader.read(
                dict(scope="draft", focus=mid, column="GOAS.ACTIVE_FLOW", mode="ego")
            )
            self.assertEqual(len(view["hub"]["catalog_units"]), 2)
            self.assertFalse(view["hub"]["readers"]["total"])
            for row in original:
                draft = store.get(row["id"])
                for tree in store.expressions(draft)["trees"]:
                    self.assertEqual(tree["sources"]["y"]["metric"]["unit"], "MW")
                    self.assertFalse(draft["document"]["logic_ir"]["mappings"])
            with self.assertRaisesRegex(ValueError, "different metric evidence"):
                metrics.install(path, dict(result, dictionary="0" * 64))
            with store.connect() as db:
                db.execute("UPDATE metric_checks SET payload='{}'")
            self.assertEqual(reader.read(params)["matches"]["total"], 0)
