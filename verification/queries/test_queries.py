"""Two synthetic JARs. The expected behavior is never an input to discovery or inference."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from analyzer import contextual as ctx, grounding
from analyzer.field import encode
from analyzer.queries import QueryScan, shape
from analyzer.receive import unpack
from analyzer.semantic import annotations, contextual_data
from analyzer.store import save
from verification.goas.evaluation.lineage import offline_audit
from workbench.drafts import Drafts
from workbench.explore import GraphReader
from .fixture import ANCHORS, BUILD, CATALOG, ROOT, VARIANTS, build, scan, run, versions

from .behavior import CASES, outputs


class QueryTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.versions = versions()

    def test_all_outputs_and_controlled_differences(self):
        baseline = outputs(self.versions["base"])
        self.assertEqual(baseline[1], (100, 52, -48))
        self.assertEqual(baseline[5], (72, 82, 10))
        self.assertEqual(baseline[3], (0, 92, 92))
        for key, expected in {
            "base": (0, 0, 0),
            "exclusive": (2, 0, 2),
            "swap": (0, 12, 12),
            "return": (2, 0, 2),
        }.items():
            report = self.versions[key]
            actual = run(BUILD / key, CASES)
            self.assertEqual(outputs(report), actual)
            self.assertEqual(
                expected,
                tuple(
                    sum(a[j] != b[j] for a, b in zip(actual, baseline, strict=True))
                    for j in range(3)
                ),
            )
            self.assertEqual(report["calls"], self.versions["base"]["calls"])
            self.assertFalse(report["executable"])
            self.assertFalse(report["gaps"])

    def test_parameter_mapping_and_authorized_identifiers(self):
        for version in VARIANTS:
            folder = BUILD / version
            raw = (folder / "transfer.json").read_bytes()
            for secret in [
                b"SELECT ",
                b" FROM ",
                b" WHERE ",
                b"secret",
                b"not_allowed",
                b"hidden",
                b"Runner",
            ]:
                self.assertNotIn(secret, raw)
            report = self.versions[version]
            u = report["units"][2]
            self.assertEqual(len(u["query_paths"]), 2)
            stock, plan = u["query_paths"]
            self.assertEqual(
                [x["parameter"] for x in stock["predicates"]],
                [0, 1, 2] if version == "swap" else [0, 2, 1],
            )
            self.assertEqual([x["parameter"] for x in plan["predicates"]], [0, 2, 2])
            self.assertEqual([x["bind"] for x in plan["predicates"]], [1, 2, 3])
            self.assertEqual(
                plan["predicates"][1]["op"], "lt" if version == "exclusive" else "le"
            )
            self.assertEqual(len(plan["path"]), 3)
            self.assertEqual(plan["columns"], ["base_qty", "alt_qty"])

    def test_masks_and_missing_dictionary(self):
        report = self.versions["base"]
        data = contextual_data(report, "", True)
        grounding.prepare(report, data, CATALOG, None)
        graph = ctx.paths(report)
        catalog = ctx.project_catalog(CATALOG)
        for i, expected in enumerate(
            ({"plan"}, {"observation"}, {"plan", "observation"})
        ):
            request = ctx.context_for(data, graph, [i], catalog, {}, {})
            candidate = request["candidates"][0]
            self.assertTrue(candidate["allow_title"])
            self.assertEqual(set(candidate["catalog_hits"]), expected)
            # The public bus API is the one retained anchor in a masked request.
            self.assertIn("query_legend", request)
            encoded = json.dumps(request)
            self.assertIn(ANCHORS[0], encoded)
            application = encoded.replace(ANCHORS[0], "")
            for token in (
                "stock_plan",
                "stock_obs",
                "sandbox/q",
                "base_qty",
                "area_code",
                "start_day",
                "SELECT",
            ):
                self.assertNotIn(token, application)
        missing = deepcopy(CATALOG)
        del missing["object_types"][0]["query_source"]["labels"]["start_day"]
        data = contextual_data(report, "", True)
        grounding.prepare(report, data, missing, None)
        self.assertEqual(
            [c["allow_title"] for c in data["candidates"]], [False, True, False]
        )
        self.assertEqual(
            data["candidates"][0]["query_inputs"]["reads"][0]["gap"],
            "missing_query_field",
        )

    def test_unapproved_statement_unsupported_binds_and_dynamic_values(self):
        for before, after, gap in (
            ("stock_plan WHERE", "unapproved WHERE", "not_allowlisted"),
            ("start_day <= ?", "start_day <= 21494", "unsupported_query"),
            (" AND start_day <= ?", "", "bind_count"),
            ('end_day > ?", s, m, m', 'end_day > ?", s, m + 1, m', "unknown_parameter"),
            (
                '"SELECT base_qty, alt_qty FROM stock_plan WHERE area_code = ? AND start_day <= ? AND end_day > ?"',
                "s",
                "nonconstant_query",
            ),
        ):
            with self.subTest(gap=gap), TemporaryDirectory() as tmp:
                folder = Path(tmp)
                build(folder, [("W", before, after)])
                report = scan(folder)
                self.assertEqual(report["units"][0]["query_paths"][0]["gap"], gap)
                self.assertNotIn("unapproved", (folder / "transfer.json").read_text())
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    outputs(report)
                data = contextual_data(report, "", True)
                grounding.prepare(report, data, CATALOG, None)
                self.assertFalse(data["candidates"][2]["allow_title"])

    def test_replay_field_scope_and_revocation(self):
        report = self.versions["base"]
        raw = deepcopy(CATALOG)
        raw["object_types"][0]["field_labels"].append("未查询金额")
        audit = offline_audit(report, raw, grounded=True)
        self.assertIn("起始日 ≤ 参数 2", audit["items"][2]["basis"])
        with self.assertRaises(ValueError):
            annotations(self.versions["swap"], audit, raw)
        altered = deepcopy(audit)
        altered["items"][2]["basis"] = altered["items"][2]["basis"].replace("≤", "<")
        with self.assertRaisesRegex(ValueError, "changed static basis"):
            annotations(report, altered, raw)
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            save(report, directory, "qa", audit=audit, catalog=raw)
            db = Drafts(directory)
            reader = GraphReader(db)
            reader.read({})
            edges = reader.graph["edges"]
            self.assertEqual(sum(e["relation"] == "returns_to" for e in edges), 2)
            for field, count in [("起始日", 2), ("批次", 2), ("未查询金额", 0)]:
                found = reader.read(dict(scope="draft", kind="unit", query=field))
                self.assertEqual(found["matches"]["total"], count, field)
            for row in db.list():
                draft = db.get(row["id"])
                doc = draft["document"]
                self.assertFalse(doc["logic_ir"]["mappings"])
                self.assertFalse(doc["logic_ir"]["rules"])
                view = db.expressions(draft)["derived"]
                self.assertEqual(view["status"], "return")
                self.assertFalse(view["executable"])
                reads = view["query"]["reads"]
                self.assertEqual(len(reads), 2 if ".c:" in view["entry"] else 1)
                for item in reads:
                    self.assertEqual(item["site"], item["path"][-1])
                    self.assertEqual(
                        item["fields"][0],
                        "计划数量" if item["term"] == "plan" else "库存数量",
                    )
                doc["knowledge"]["evidence"] = [
                    e
                    for e in doc["knowledge"]["evidence"]
                    if e["project"] != "AKG-Catalog"
                ]
                stale = db.expressions(draft)["derived"]
                self.assertEqual(stale["status"], "partial")
                for item in stale["query"]["reads"]:
                    self.assertNotIn("label", item)
                    self.assertEqual(item["label_gap"], "no_bound_catalog")
                doc["logic_ir"]["tools"][0]["revision"] = "d" * 64
                self.assertIsNone(db.expressions(draft))

    def test_grammar_and_rehashed_shape_tampering(self):
        allowed = {"t": {"c", "k"}}
        prefix = "SELECT c FROM t WHERE k = ?"
        self.assertIn("predicates", shape(prefix, allowed, 1))
        for text in [
            prefix + " -- log",
            prefix + " OR k = ?",
            prefix + ";",
            prefix + " AND 1=1",
            prefix.replace("c ", "* "),
            prefix + " ORDER BY k",
            prefix.replace("c ", "c, c "),
        ]:
            self.assertIn("gap", shape(text, allowed, 1))
        with self.assertRaises(ValueError):
            QueryScan(
                dict(
                    json.loads((ROOT / "policy.json").read_text()),
                    tables={"t": ["bad name"]},
                )
            )
        original = json.loads((BUILD / "base/transfer.json").read_text())["payload"]
        for edit in [
            lambda x: x.update(literal=9999),
            lambda x: x.update(offset=True),
            lambda x: x.update(raw="secret"),
            lambda x: x["predicates"].pop(),
            lambda x: x["predicates"][0].update(op="drop"),
            lambda x: x.update(table="x; SELECT"),
        ]:
            payload = deepcopy(original)
            edit(payload["queries"]["observations"][0])
            with self.assertRaises(ValueError):
                unpack(
                    encode(
                        dict(
                            payload=payload, sha256=sha256(encode(payload)).hexdigest()
                        )
                    )
                )
