"""Catalog hints are not mappings, field measurements or permissions."""

from copy import deepcopy
from unittest import TestCase

from akg.knowledge import digest
from workbench.explore import Projection
from workbench.graph import build_graph, sample_document


def draft(ns, catalog="a" * 64):
    doc = sample_document()
    doc["logic_ir"]["mappings"] = []
    entry = "app/A.read:()I"
    ref = "f" * 64
    key = digest([ns, entry, ref])[:32]
    doc["knowledge"].update(
        unit=ns + "-" + digest(entry)[:16],
        evidence=[
            dict(project=ns, ref=ref, item=entry, scope=""),
            dict(project="AKG-LLM", ref="b" * 64, item="model", scope=""),
            dict(project="AKG-Catalog", ref=catalog, item="object", scope=""),
        ],
    )
    hint = dict(
        term="line", label="线路", fields=["有功潮流"], sites=[3], catalog=catalog
    )
    source = (
        ref,
        {entry: dict(site_ids=[3])},
        dict(catalog=catalog, audit="b" * 64, source_hints=[hint], hints=[hint]),
    )
    return key, doc, source


class CatalogTests(TestCase):
    def test_reverse_scope_snapshot_and_no_write(self):
        rows = [draft("a"), draft("b"), draft("c", "c" * 64)]
        graph = build_graph([(k, d) for k, d, _ in rows], {k: s for k, _, s in rows})
        index = Projection(graph, "draft")
        models = [n for n in index.nodes.values() if n.get("catalog_ref")]
        self.assertEqual(len(models), 2)
        mid = models[0]["id"]
        self.assertEqual(
            index.view(query="有功潮流", kind="unit")["matches"]["total"], 3
        )
        view = index.view(focus=mid, mode="ego", column="有功潮流")
        self.assertEqual(len(view["hub"]["catalog_units"]), 2)
        self.assertEqual(view["left"]["total"], 2)
        self.assertEqual(view["hub"]["writers"]["total"], 0)
        self.assertEqual(view["hub"]["readers"]["total"], 0)
        for mode in ["focus", "lineage", "ego"]:
            for role, column in [
                ("input", "有功潮流"),
                ("output", ""),
                ("", "无此字段"),
            ]:
                v = index.view(focus=mid, role=role, column=column, mode=mode)
                self.assertFalse([e for e in v["edges"] if e.get("catalog_basis")])
        self.assertNotIn(mid, Projection(graph, "fixture").nodes)
        unit = index.view(focus="unit:" + digest(rows[0][0]), mode="focus")["hub"]
        self.assertEqual(unit["catalog_models"][0]["basis"], "cited")
        self.assertEqual(unit["output_models"], [])

    def test_missing_evidence_and_legacy(self):
        key, doc, source = draft("a")

        def edges(row, meta):
            return [
                e
                for e in build_graph([(key, row)], {key: meta})["edges"]
                if e.get("catalog_basis")
            ]

        for pos in range(3):
            changed = deepcopy(doc)
            changed["knowledge"]["evidence"].pop(pos)
            self.assertFalse(edges(changed, source))
        changed = deepcopy(source)
        changed[2]["source_hints"][0]["sites"] = [9]
        self.assertFalse(edges(doc, changed))
        changed = deepcopy(source)
        next(iter(changed[1].values()))["entry"] = "app/B.read:()I"
        self.assertFalse(edges(doc, changed))
        changed = deepcopy(source)
        changed[2]["hints"] = []
        self.assertEqual(edges(doc, changed)[0]["catalog_basis"], "matched")
        source[2].pop("source_hints")
        self.assertEqual(edges(doc, source)[0]["catalog_basis"], "posthoc")
