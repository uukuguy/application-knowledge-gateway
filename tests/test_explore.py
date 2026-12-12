from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from verification.graph_scale import examples
from workbench.drafts import Drafts
from workbench.explore import GraphReader, Projection
from workbench.graph import build_graph, sample_document


class ExploreTests(TestCase):
    def test_overview_and_bounded_projection(self):
        small = Projection(build_graph([]))
        self.assertEqual(small.view()["mode"], "overview")
        lab = small.view(mode="focus")
        self.assertEqual({n["kind"] for n in lab["nodes"]}, {"unit", "model", "tool"})
        self.assertEqual(small.view(query="SECTION_B")["center"]["label"], "断面")
        self.assertEqual(small.view(query="nothing")["nodes"], [])
        graph = build_graph(examples(13))
        index = Projection(graph)
        self.assertFalse(index.small)
        shared = next(n["id"] for n in graph["nodes"] if n["label"] == "fixture.Shared")
        ids = []
        for i in range(3):
            view = index.view(focus=shared, mode="overview", left=i)
            self.assertEqual(view["mode"], "focus")
            self.assertLessEqual(len(view["nodes"]), 7)
            self.assertEqual(view["left"]["total"], 13)
            self.assertEqual(len(view["edges"]), 2 * len(view["left"]["items"]))
            ids.extend(view["left"]["items"])
        self.assertEqual(len(set(ids)), 13)
        self.assertEqual(len(ids), 13)
        self.assertEqual(index.view(query="DEMO-00013")["center"]["id"], ids[-1])
        self.assertEqual(index.view(kind="unit", results=1)["matches"]["total"], 15)

    def test_role_and_scope_are_applied_before_paging(self):
        graph = build_graph(examples(13))
        index = Projection(graph)
        shared = next(n["id"] for n in graph["nodes"] if n["label"] == "fixture.Shared")
        inputs = index.view(focus=shared, column="status", role="input")
        outputs = index.view(focus=shared, column="status", role="output")
        self.assertEqual(inputs["left"]["total"], 7)
        self.assertEqual(outputs["left"]["total"], 6)
        self.assertTrue(
            set(inputs["left"]["items"]).isdisjoint(outputs["left"]["items"])
        )
        self.assertTrue(
            all(e["mapping"]["column"] == "status" for e in inputs["edges"])
        )
        self.assertEqual(index.view(focus=shared, column="unknown")["edges"], [])
        self.assertIsNone(
            Projection(graph, "fixture").view(query="DEMO-00013")["center"]
        )
        self.assertEqual(Projection(graph, "fixture").view()["total"], 4)
        self.assertEqual(
            Projection(graph, "knowledge").view()["counts"].get("jar", 0), 0
        )
        self.assertEqual(Projection(graph, "draft").view()["total"], 16)

    def test_graph_reader_refreshes_after_external_save(self):
        with TemporaryDirectory() as directory:
            reader = GraphReader(Drafts(Path(directory)))
            store = Drafts(Path(directory))
            self.assertEqual(reader.read({"scope": "draft"})["total"], 0)
            doc = sample_document()
            saved = store.save({"id": None, "revision": None, "document": doc})
            self.assertEqual(reader.read({"scope": "draft"})["total"], 4)
            doc["logic_ir"]["mappings"] = []
            store.save(
                {"id": saved["id"], "revision": saved["revision"], "document": doc}
            )
            self.assertEqual(reader.read({"scope": "draft"})["total"], 3)
            for bad in (
                {"scope": "*"},
                {"results": -1},
                {"column": None},
                {"mode": "execute"},
            ):
                with self.assertRaises(ValueError):
                    reader.read(bad)
