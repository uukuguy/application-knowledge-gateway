"""Graph identity, synthetic lineage and compatibility with pre-IR drafts."""

from copy import deepcopy
from unittest import TestCase

from akg.knowledge import card, digest
from akg.provider import registration
from workbench.drafts import InvalidDraft, logic, simulate, validate, validate_candidate
from workbench.graph import build_graph, sample_document


class GraphTests(TestCase):
    def test_s07_has_only_knowledge_and_candidates(self):
        g = build_graph([])
        self.assertFalse(g["executable"])
        nodes = {n["id"]: n for n in g["nodes"]}
        s07 = next(
            n for n in nodes.values() if n["kind"] == "unit" and n["code"] == "S07"
        )
        self.assertIsNone(s07["logic_ir"])
        self.assertEqual(s07["revision"], card()["revision"])
        incoming = [e for e in g["edges"] if e["target"] == s07["id"]]
        self.assertEqual([e["relation"] for e in incoming], ["describe"])
        tool = nodes[incoming[0]["source"]]
        self.assertEqual(tool["label"], registration()["tools"][0]["name"])
        self.assertFalse([e for e in g["edges"] if e["target"] == tool["id"]])
        self.assertEqual(
            [e["relation"] for e in g["edges"] if e["source"] == s07["id"]],
            ["candidate"] * 3,
        )

    def test_distinct_drafts_share_versioned_sources_and_models(self):
        a = sample_document()
        b = deepcopy(a)
        b["logic_ir"]["mappings"][0].update(role="input", field="other")
        g = build_graph([("a", a), ("b", b)])
        drafts = [n for n in g["nodes"] if n.get("draft")]
        self.assertEqual(len(drafts), 2)
        self.assertNotEqual(drafts[0]["revision"], drafts[1]["revision"])
        self.assertEqual(len([n for n in g["nodes"] if n["kind"] == "jar"]), 1)
        self.assertEqual(len([n for n in g["nodes"] if n["kind"] == "tool"]), 2)
        mapping = [e for e in g["edges"] if e["relation"] == "mapping"]
        self.assertEqual(len({e["source"] for e in mapping}), 3)
        self.assertEqual(len({e["target"] for e in mapping}), 1)
        self.assertEqual({e["mapping"]["field"] for e in mapping}, {"result", "other"})
        tool = next(n["tool"] for n in g["nodes"] if n.get("contract"))
        b["logic_ir"]["tools"] = [tool]
        self.assertEqual(
            len([n for n in build_graph([("b", b)])["nodes"] if n["kind"] == "tool"]), 2
        )
        b["logic_ir"]["tools"][0]["revision"] = "other"
        self.assertEqual(
            len([n for n in build_graph([("b", b)])["nodes"] if n["kind"] == "tool"]), 3
        )

    def test_lineage_rejects_broken_paths_and_overrides(self):
        value = {
            "schema": "akg.tool-candidate/1",
            "executable": False,
            "tool": sample_document()["logic_ir"]["tools"][0],
        }
        validate_candidate(value)
        for mutation in ({"executable": True}, {"code": "ignored"}):
            with self.assertRaises(InvalidDraft):
                validate_candidate({**value, **mutation})
        for change in (
            {"offset": -1},
            {"wrapper_depth": 0},
            {"callee": "wrong/Owner.run:()V"},
        ):
            t = deepcopy(value)
            tool = t["tool"]
            tool["lineage"]["calls"][0].update(change)
            tool["revision"] = digest(tool["lineage"])
            with self.assertRaises(InvalidDraft):
                validate_candidate(t)
        value["tool"]["lineage"]["skipped"] += 1
        with self.assertRaises(InvalidDraft):
            validate_candidate(value)

    def test_rules_are_read_from_the_ir_and_legacy_inputs_still_work(self):
        old = {
            "knowledge": card()["knowledge"],
            "rules": [
                {
                    "name": "demo",
                    "decision": "include",
                    "source": "fixture",
                    "conditions": [{"field": "value", "op": "eq", "value": "x"}],
                }
            ],
        }
        current = {"knowledge": old["knowledge"], "logic_ir": logic(old)}
        for doc in (old, current):
            result = simulate(
                {
                    "document": doc,
                    "cases": [{"input": {"value": "x"}, "expected": "include"}],
                }
            )
            self.assertTrue(result["results"][0]["passed"])
            self.assertEqual(result["revision"], digest(doc))
        with self.assertRaises(InvalidDraft):
            validate({**current, "rules": []})
        current["logic_ir"]["mappings"] = [
            {"field": "x", "column": "v", "model": "a.b", "role": "execute"}
        ]
        with self.assertRaises(InvalidDraft):
            validate(current)

    def test_optional_group_metadata_and_module_extraction(self):
        doc = sample_document()
        base_rev = digest(doc)
        g_base = build_graph([("base", doc)])
        s07_node = next(n for n in g_base["nodes"] if n["kind"] == "unit" and n["code"] == "S07")
        self.assertEqual(s07_node["group"], "默认分组")
        self.assertEqual(s07_node["group_source"], "default")
        self.assertEqual(s07_node["origin"], "contract")

        jar_default = next(n for n in g_base["nodes"] if n["kind"] == "jar")
        self.assertEqual(jar_default["label"], "fixture.jar")
        self.assertEqual(jar_default["path_source"], "inferred")

        grouped = deepcopy(doc)
        grouped["logic_ir"]["group"] = "现货交易域"
        grouped["logic_ir"]["tools"][0]["lineage"]["jar_path"] = "/opt/sgai/apps/sgai-trade-service.jar"
        grouped["logic_ir"]["tools"][0]["revision"] = digest(grouped["logic_ir"]["tools"][0]["lineage"])
        validate(grouped)

        authored = deepcopy(doc)
        authored["knowledge"].update(unit="AUTH-01", title="手工编写风控规则")
        authored["logic_ir"]["tools"] = []
        validate(authored)

        g = build_graph([("g1", grouped), ("a1", authored)])
        unit_node = next(n for n in g["nodes"] if n.get("draft") == "g1")
        self.assertEqual(unit_node["group"], "现货交易域")
        self.assertEqual(unit_node["group_source"], "explicit")
        self.assertEqual(unit_node["origin"], "distilled")

        auth_node = next(n for n in g["nodes"] if n.get("draft") == "a1")
        self.assertEqual(auth_node["origin"], "authored")
        self.assertEqual(auth_node["group_source"], "default")

        explicit_jar = next(n for n in g["nodes"] if n["kind"] == "jar" and n.get("path_source") == "explicit")
        self.assertEqual(explicit_jar["label"], "sgai-trade-service.jar")
        self.assertEqual(explicit_jar["path"], "/opt/sgai/apps/sgai-trade-service.jar")

        self.assertEqual(digest(doc), base_rev)
        too_long = deepcopy(grouped)
        too_long["logic_ir"]["group"] = "x" * 65
        with self.assertRaises(InvalidDraft):
            validate(too_long)
