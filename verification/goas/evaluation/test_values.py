"""Adversarial synthetic value and graph checks; no model, database provider or network."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from analyzer import metrics
from analyzer.returns import walk
from analyzer.semantic import annotations, contextual_data
from analyzer.store import save
from workbench.drafts import Drafts
from workbench.explore import GraphReader
from .lineage import offline_audit, variant, run_fixture
from .returns import BASE, FLOW, MARGIN, BALANCE, RISK, HEAVY, scan, reduction, FIXTURE
from .verify import ROOT, BUILD


def load(path):
    return json.loads(path.read_text())


class ValueTests(TestCase):
    def setUp(self):
        self.report = load(BUILD / "returns/report.json")
        root = ROOT / "values"
        self.raw = load(root / "catalog.json")
        self.inputs = dict(
            rows=load(root / "row-contract.json"),
            dictionary=load(root / "metric-dictionary.json"),
        )

    def verify(self):
        return metrics.verify(self.report, self.raw, self.inputs)

    def test_result_chain(self):
        proof = self.verify()
        self.assertFalse(proof["executable"])
        pairs = {p["method"]: p for p in proof["pairs"]}
        self.assertEqual(set(pairs), {HEAVY, FLOW})
        self.assertEqual(pairs[FLOW]["x"]["code"], "GOAS.SIGN")
        self.assertEqual(pairs[FLOW]["y"]["code"], "GOAS.ACTIVE_FLOW")
        self.assertEqual(
            pairs[FLOW]["output"], dict(quantity="active_power", unit="MW")
        )
        values = {v["method"]: v for v in proof["values"]}
        self.assertEqual(set(values), {BALANCE, MARGIN})
        self.assertEqual(values[BALANCE]["output"]["unit"], "MWh")
        self.assertEqual(values[MARGIN]["output"]["unit"], "MW")
        self.assertEqual(
            [r["code"] for r in values[MARGIN]["reads"]],
            ["GOAS.LIMIT_B", "GOAS.LIMIT_A"],
        )
        (dep,) = values[MARGIN]["dependencies"]
        self.assertEqual(self.report["units"][dep["candidate"]]["entry"], FLOW)
        self.assertEqual(self.report["calls"][dep["site"]]["callee"], FLOW)
        for item in self.raw["object_types"]:
            item.get("field_labels", []).reverse()
        self.assertEqual(self.verify()["values"], proof["values"])

    def test_no_silent_quantity_or_key_conversions(self):
        initial = self.inputs
        for key, col, quantity, unit, message in [
            ("limit", 0, "active_power", "kW", "incompatible branch"),
            ("lines", 2, "apparent_power", "MVA", "incompatible operands"),
            ("backup", 0, "energy", "kWh", "incompatible branch"),
            ("members", 1, "active_power", "MW", "unverified multiplier"),
        ]:
            self.inputs = deepcopy(initial)
            source = next(s for s in self.inputs["rows"]["sources"] if s["key"] == key)
            source["columns"][col]["unit"] = unit
            metric = next(
                m
                for m in self.inputs["dictionary"]["metrics"]
                if (m["key"], m["column"]) == (key, col)
            )
            metric.update(quantity=quantity, unit=unit)
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, message):
                self.verify()
        for key, change, message in [
            (
                "members",
                lambda r: r["columns"][0].update(identity="circuit"),
                "incompatible join",
            ),
            ("limit", lambda r: r.update(encoding="scalar"), "encoding mismatch"),
            ("backup", lambda r: r.update(reader_sha256="f" * 64), "version mismatch"),
            ("energy", lambda r: r["columns"].reverse(), "column order"),
        ]:
            self.inputs = deepcopy(initial)
            change(next(s for s in self.inputs["rows"]["sources"] if s["key"] == key))
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, message):
                self.verify()
        self.inputs = initial
        child = next(
            n for n in walk(self.report["returns"][MARGIN]["root"]) if "unit" in n
        )
        child["site"] = 0
        with self.assertRaisesRegex(ValueError, "wrong numeric dependency"):
            self.verify()

    def test_masked_model_and_atomic_audit(self):
        data = contextual_data(self.report, "", True)
        metrics.attach(self.report, self.raw, self.inputs, data)
        self.assertNotIn("goas/", json.dumps(data))
        for candidate, unit in zip(
            data["candidates"], self.report["units"], strict=True
        ):
            self.assertEqual(
                "synthetic_value_checks" in candidate,
                unit["entry"] in (MARGIN, BALANCE, RISK),
            )
            self.assertEqual(
                "GOAS.SIGN" in json.dumps(candidate),
                unit["entry"] in (FLOW, MARGIN, RISK),
            )
        audit = offline_audit(self.report, self.raw, self.inputs)
        annotations(self.report, audit, self.raw)
        audit["metric_inputs"]["dictionary"]["metrics"][-1]["code"] = "altered"
        with self.assertRaisesRegex(ValueError, "changed relationship"):
            annotations(self.report, audit, self.raw)

    def test_graph_and_ast_are_scoped(self):
        audit = offline_audit(self.report, self.raw, self.inputs)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            save(self.report, path, "test-values", audit=audit, catalog=self.raw)
            db = Drafts(path)
            before = db.list()
            metrics.install(path, self.verify())
            reader = GraphReader(db)
            self.assertEqual(before, db.list())
            for key, size in [
                ("SIGN", 3),
                ("ACTIVE_FLOW", 4),
                ("LIMIT_A", 2),
                ("LIMIT_B", 2),
                ("EXTRA_IN", 2),
                ("SUPPLY", 2),
            ]:
                view = reader.read(
                    dict(scope="draft", kind="unit", query="GOAS." + key)
                )
                self.assertEqual(view["matches"]["total"], size, key)
            for row in before:
                draft = db.get(row["id"])
                self.assertEqual(draft["document"]["logic_ir"]["mappings"], [])
                self.assertEqual(draft["document"]["logic_ir"]["rules"], [])
                view = db.expressions(draft)
                text = json.dumps(view)
                self.assertEqual(
                    "GOAS.LIMIT_A" in text, view["entry"] in (MARGIN, RISK)
                )
                self.assertEqual(
                    "GOAS.SIGN" in text, view["entry"] in (FLOW, MARGIN, RISK)
                )
                if view["entry"] == MARGIN:
                    self.assertTrue(
                        view["trees"][0]["formula"].endswith("绝对值(候选 #4))")
                    )
                    self.assertIn("限额 A[0]", view["trees"][0]["formula"])
                    draft["document"]["knowledge"]["evidence"] = [
                        e
                        for e in draft["document"]["knowledge"]["evidence"]
                        if e["project"] != "AKG-Catalog"
                    ]
                    self.assertNotIn("GOAS.LIMIT_A", json.dumps(db.expressions(draft)))

    def test_fold_variants_and_missing_key(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for idx, (before, after, expected) in enumerate(
                [
                    ("total += power", "total -= power", -70),
                    (
                        "Rules.values(repo.lines(), 2)",
                        "Rules.values(repo.lines(), 1)",
                        280,
                    ),
                    (
                        "power.get(member[0]) * Integer.parseInt(member[1])",
                        "Integer.parseInt(member[1]) * power.get(member[0])",
                        70,
                    ),
                    ("int total = 0", "int total = 11", None),
                ]
            ):
                folder = root / str(idx)
                folder.mkdir()
                service = variant(folder, before, after)
                self.report = scan(folder, service)
                if expected is None:
                    self.assertIn("gap", self.report["returns"][FLOW])
                    self.assertNotIn(
                        MARGIN, {v["method"] for v in self.verify()["values"]}
                    )
                    continue
                self.assertEqual(reduction(self.report, FIXTURE), expected)
                self.assertEqual(
                    int(run_fixture(service).stdout.splitlines()[5]), expected
                )
                if expected == 280:
                    with self.assertRaisesRegex(ValueError, "incompatible branch"):
                        self.verify()
            report = load(BUILD / "returns/report.json")
            for overrides, expected in [
                ({"lines": "L1,500,90;L2,220,20;L1,500,40"}, 20),
                ({"members": "L1,1;L1,1;L2,-1"}, 160),
                ({"members": ""}, 0),
                ({"members": "L1,30000000"}, -1594967296),
            ]:
                props = root / "input.properties"
                props.write_text("".join(f"{k}={v}\n" for k, v in overrides.items()))
                self.assertEqual(reduction(report, FIXTURE | overrides), expected)
                self.assertEqual(
                    int(run_fixture(BASE, props).stdout.splitlines()[5]), expected
                )
            props.write_text("members=NO_MATCH,1\n")
            with self.assertRaises(KeyError):
                reduction(report, FIXTURE | dict(members="NO_MATCH,1"))
            self.assertIn("NullPointerException", run_fixture(BASE, props).stderr)

    def test_direct_consumption_isolated_by_application_and_report(self):
        from analyzer.contextual import digest
        from workbench.scan import dependencies

        reversed_report = load(BUILD / "returns/reversed.json")
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            batches = [
                ("one", self.report),
                ("two", self.report),
                ("one", reversed_report),
            ]
            for name, report in batches:
                save(
                    report,
                    path,
                    name,
                    audit=offline_audit(report, self.raw, self.inputs),
                    catalog=self.raw,
                )
                metrics.install(path, metrics.verify(report, self.raw, self.inputs))

            db = Drafts(path)
            viewer = GraphReader(db)
            viewer.read({})
            index = {n["id"]: n for n in viewer.graph["nodes"]}
            edges = [e for e in viewer.graph["edges"] if e["relation"] == "returns_to"]
            self.assertEqual(len(edges), 12)
            for edge in edges:
                a, b = index[edge["source"]], index[edge["target"]]
                self.assertEqual(a["derived"]["report"], b["derived"]["report"])
                self.assertEqual(a["code"].split("-")[0], b["code"].split("-")[0])
                self.assertFalse(a["derived"]["executable"])
                self.assertIn(
                    (a["derived"]["entry"], b["derived"]["entry"]),
                    {(FLOW, MARGIN), (MARGIN, RISK), (HEAVY, RISK), (BALANCE, RISK)},
                )
            key = digest(["one", MARGIN, digest(self.report)])[:32]
            node = next(n for n in index.values() if n.get("draft") == key)
            ego = viewer.read(dict(focus=node["id"], mode="ego", hops=1))
            self.assertEqual(ego["hub"]["total_value_inputs"], 1)
            self.assertEqual(ego["hub"]["total_value_users"], 1)
            self.assertEqual(
                index[ego["hub"]["value_inputs"][0]["id"]]["derived"]["entry"], FLOW
            )
            self.assertEqual(
                index[ego["hub"]["value_users"][0]["id"]]["derived"]["entry"], RISK
            )
            self.assertEqual(
                len([e for e in ego["edges"] if e["relation"] == "returns_to"]), 2
            )
            self.assertNotIn(
                "returns_to",
                {
                    e["relation"]
                    for e in viewer.read(
                        dict(focus=node["id"], mode="ego", column="GOAS.LIMIT_A")
                    )["edges"]
                },
            )
            unit = next(u for u in self.report["units"] if u["entry"] == MARGIN)
            changed = deepcopy(self.report)
            target = next(
                n for n in walk(changed["returns"][MARGIN]["root"]) if "unit" in n
            )
            target["offset"] += 1
            self.assertEqual(dependencies(changed, unit), [])
            draft = db.get(key)
            draft["document"]["knowledge"]["title"] = "界面复核标题"
            db.save({k: draft[k] for k in ("id", "revision", "document")})
            self.assertTrue(db.expressions(db.get(key))["derived"]["dependencies"])
            draft = db.get(key)
            tool = draft["document"]["logic_ir"]["tools"][0]
            tool["lineage"]["jar_sha256"] = "a" * 64
            tool["revision"] = digest(tool["lineage"])
            db.save({k: draft[k] for k in ("id", "revision", "document")})
            self.assertIsNone(db.expressions(db.get(key)))
            viewer.read({})
            remaining = [
                e for e in viewer.graph["edges"] if e["relation"] == "returns_to"
            ]
            self.assertEqual(len(remaining), 10)
            self.assertFalse(
                any(node["id"] in [e["source"], e["target"]] for e in remaining)
            )
            self.assertFalse(
                any(
                    e["source"] == node["id"] and "catalog_basis" in e
                    for e in viewer.graph["edges"]
                )
            )
