"""Replay the public position contrast locally with empty model responses."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from akg.knowledge import digest
from analyzer import contextual as ctx, grounding, position_evidence, semantic
from analyzer.store import project
from verification.goas.evaluation.lineage import offline_audit
from workbench.catalog_links import catalog_links
from workbench.graph import build_graph
from workbench.scan import view_for
from .field_trials import collect
from .position_compare import compare
from .position_inference import inputs


class PositionInference(TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as folder:
            r, profile, _, windows, results = collect(Path(folder))
        cls.report = r
        cls.raw, cls.cases = inputs(r, profile, windows, results)
        cls.catalog = ctx.project_catalog(cls.raw)
        (shape,) = profile["selector_shapes"]
        cls.entry = shape["entry"]
        cls.i = next(i for i, u in enumerate(r["units"]) if u["entry"] == cls.entry)
        cls.audits = [
            offline_audit(r, cls.raw, grounded=True, position_trial=cls.cases.get(name))
            for name in ("baseline", "first", "second")
        ]

    def data(self, proof=None, masked=True):
        data = semantic.contextual_data(self.report, "", masked)
        if proof:
            position_evidence.attach(
                self.report, self.raw, data, proof, digest(proof), masked
            )
        grounding.prepare(self.report, data, self.raw, None)
        return data

    def test_masked_request_has_only_the_affected_positions(self):
        graph = ctx.paths(self.report)
        ids = next(group for group in ctx.batches(graph) if self.i in group)
        baseline = self.data()
        self.assertFalse(any(c["allow_title"] for c in baseline["candidates"]))
        for name, term, labels in (
            ("first", "line", ["电压等级", "标识"]),
            ("second", "rating", ["额定容量", "设备标识"]),
        ):
            data = self.data(self.cases[name])
            request = ctx.context_for(data, graph, ids, self.catalog, {}, {})
            text = json.dumps(request, ensure_ascii=False)
            for marker in (
                "goas/",
                "circuits",
                "Q1",
                "Q5",
                "有功潮流",
                "reader_sha256",
                "position_sha256",
                "observer",
                "references",
                "synthetic_pipelines",
            ):
                self.assertNotIn(marker, text)
            self.assertEqual(request["catalog"][term]["fields"], labels)
            enabled = [c for c in data["candidates"] if c["allow_title"]]
            self.assertEqual([c["id"] for c in enabled], [self.i])
            self.assertEqual(enabled[0]["entry_evidence"]["checked_fields"], [])
            for old, new in zip(
                baseline["candidates"], data["candidates"], strict=True
            ):
                if old["id"] != self.i:
                    self.assertEqual(old, new)

    def test_wrong_keys_views_revisions_and_ordered_checks(self):
        for name in ("tie", "drift"):
            with self.assertRaises(ValueError):
                self.data(self.cases[name])
        with self.assertRaises(ValueError):
            self.data(self.cases["first"], masked=False)
        mutations = [
            lambda x: x.update(source="sqlite_snapshot"),
            lambda x: x.update(executable=True),
            lambda x: x.update(production_verified=True),
            lambda x: x.update(reader=digest("different")),
            lambda x: x.update(package=digest("other")),
            lambda x: x.update(catalog=digest("other")),
            lambda x: x.update(notes="unverified"),
            lambda x: x["batches"].pop(),
            lambda x: x["tables"][1].update(primary=0),
            lambda x: x["tables"][1].update(fields=[1, 1]),
            lambda x: x["tables"][1].update(fields=[1, False]),
            lambda x: x["batches"][0]["observed"][0].__setitem__(0, 99),
            lambda x: x["batches"][0]["observed"][0].__setitem__(0, "identifier"),
            lambda x: x["batches"][0]["observed"][0].__setitem__(0, False),
            lambda x: x["batches"][0]["checks"].pop(0),
            lambda x: x["batches"][1]["checks"].pop(),
            lambda x: x["batches"][0]["checks"][0]["outputs"].pop(),
            lambda x: x["batches"][0]["checks"][1]["outputs"].reverse(),
            lambda x: x["batches"].__setitem__(1, x["batches"][0]),
        ]
        for i, change in enumerate(mutations):
            proof = deepcopy(self.cases["first"])
            change(proof)
            with self.subTest(mutation=i), self.assertRaises(ValueError):
                self.data(proof)

    def test_even_rehashed_evidence_cannot_be_substituted_in_a_stage(self):
        for change in ("observer", "mask", "catalog", "trial", "sha", "mixed"):
            a = deepcopy(self.audits[1])
            if change == "observer":
                a["position_trial"]["observer"] = digest("other")
                a["position_sha256"] = digest(a["position_trial"])
            if change == "mask":
                a["masked"] = False
            if change == "trial":
                del a["position_trial"]
            if change == "sha":
                a["position_sha256"] = digest("wrong")
            if change == "catalog":
                a["catalog"] = digest("other")
            if change == "mixed":
                a["metric_inputs"] = {}
            with self.subTest(change=change), self.assertRaises(ValueError):
                semantic.annotations(self.report, a, self.raw)

    def test_different_fields_can_explain_the_same_program(self):
        result = compare(self.report, self.raw, *self.audits)
        self.assertEqual(result["same_ordered_checks"], [4, 4])
        self.assertTrue(result["interpretation_conflict"])
        self.assertIsNone(result["selected_mapping"])
        self.assertFalse(result["executable"] or result["published"])
        self.assertEqual(
            [o["object"] for o in result["outcomes"]], [None, "line", "rating"]
        )
        self.assertTrue(all(o["decision"] == "abstain" for o in result["outcomes"]))
        wrong = deepcopy(self.audits[2])
        wrong["profile"] = digest("other model")
        with self.assertRaises(ValueError):
            compare(self.report, self.raw, *self.audits[:2], wrong)

    def test_only_the_replayed_entry_retains_a_provisional_catalog_link(self):
        notes, details = semantic.annotations(self.report, self.audits[1], self.raw)
        owners = [m for m, d in details.items() if "position_sha256" in d]
        self.assertEqual(owners, [self.entry])
        units = {u["entry"]: u for u in self.report["units"]}
        inf = details[self.entry]
        unit = units[self.entry]
        ref = digest(self.report)
        key = digest(["anon", self.entry, ref])[:32]
        doc = project(self.report, unit, "anon", notes["notes"], inf)
        k = doc["knowledge"]

        def links():
            return list(catalog_links(key, k, (ref, units, inf)))

        (item,) = links()
        self.assertEqual(item["fields"], ["电压等级", "标识"])
        self.assertFalse(
            item["metrics"] or item["attributes"] or doc["logic_ir"]["mappings"]
        )
        trial = next(e for e in k["evidence"] if e["project"] == "AKG-ColumnTrial")
        trial["ref"] = digest("stale")
        self.assertFalse(links())
        view = view_for(self.report, unit, ref, inf, k, review=True)
        self.assertFalse(view["review"]["checks"]["executable"])
        self.assertNotIn("operator_review", view["derived"])

    def test_conflicts_are_limited_to_same_observation_and_same_scan(self):
        units = {u["entry"]: u for u in self.report["units"]}
        ref = digest(self.report)

        def drafts(audits):
            records = []
            imports = {}
            for n, audit in enumerate(audits):
                ns = f"positions-{n}"
                notes, details = semantic.annotations(self.report, audit, self.raw)
                inf = details[self.entry]
                doc = project(self.report, units[self.entry], ns, notes["notes"], inf)
                key = digest([ns, self.entry, ref])[:32]
                imports[key] = (
                    ref,
                    units,
                    dict(inf, scan_report=self.report, entry_ids={self.entry: self.i}),
                )
                records.append((key, doc))
            return records, imports

        def proposals(records, imports):
            g = build_graph(records, imports)
            self.assertFalse(g["executable"])
            return [
                n["derived"]["reader_usage"].get("trial")
                for n in g["nodes"]
                if n.get("draft") and n.get("derived")
            ]

        first, second = self.audits[1:]
        records, imports = drafts([first, first, second])
        a, b, c = proposals(records, imports)
        self.assertEqual(a, b)
        self.assertEqual(a["group"], c["group"])
        self.assertEqual((a["term"], c["term"]), ("line", "rating"))
        self.assertTrue(all(t["conflicting_assignments"] == 2 for t in (a, b, c)))
        self.assertNotIn("conflicting_assignments", proposals(records[:2], imports)[0])
        changed = deepcopy(imports)
        changed[records[-1][0]][2]["position_summary"]["condition"]["field"] = "wrong"
        rows = proposals(records, changed)
        self.assertIsNone(rows[-1])
        self.assertNotIn("conflicting_assignments", rows[0])
        removed = deepcopy(imports)
        for k in ("position_summary", "position_sha256"):
            del removed[records[-1][0]][2][k]
        self.assertIsNone(proposals(records, removed)[-1])
        records[-1][1]["logic_ir"]["tools"][0]["revision"] = digest("wrong tool")
        remaining = proposals(records, imports)
        self.assertEqual(len(remaining), 2)
        self.assertNotIn("conflicting_assignments", remaining[0])
        changed = deepcopy(self.cases["second"])
        changed["observer"] = digest("different observer")
        audit = offline_audit(
            self.report, self.raw, grounded=True, position_trial=changed
        )
        rows = proposals(*drafts([first, audit]))
        self.assertNotEqual(rows[0]["group"], rows[1]["group"])
        self.assertFalse(any("conflicting_assignments" in r for r in rows))
        with self.assertRaises(ValueError):
            compare(self.report, self.raw, self.audits[0], first, audit)

    def test_matching_does_not_override_conflicting_sdk_alias(self):
        raw = deepcopy(self.raw)
        line = next(o for o in raw["object_types"] if o["object_type"] == "line")
        line["aliases"] = ["acline"]
        for name in ("first", "second"):
            data = semantic.contextual_data(self.report, "", True)
            proof = dict(self.cases[name], catalog=digest(raw))
            if name == "first":
                position_evidence.attach(
                    self.report, raw, data, proof, digest(proof), True
                )
                self.assertEqual(
                    data["candidates"][self.i]["synthetic_positions"]["term"], "line"
                )
            else:
                with self.assertRaises(ValueError):
                    position_evidence.attach(
                        self.report, raw, data, proof, digest(proof), True
                    )
