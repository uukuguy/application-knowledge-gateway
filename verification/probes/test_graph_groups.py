from copy import deepcopy
from unittest import TestCase
from .graph_groups import assess, group


class GraphGroups(TestCase):
    def test_revision_specific_edges_and_legacy_candidates(self):
        nodes = [dict(id=k, kind="unit", scope="draft", draft=k) for k in "abc"]
        nodes.append(dict(id="m", kind="model"))
        edges = [
            dict(
                source="a",
                target="m",
                relation="candidate",
                report="r",
                catalog_fields=["X"],
            ),
            dict(source="b", target="m", relation="candidate"),
            dict(source="a", target="c", relation="returns_to", site=7),
        ]
        graph = dict(nodes=nodes, edges=edges)
        original = deepcopy(graph)
        result = assess(graph, dict(a="same", b="same"))
        self.assertEqual(result["groups"]["unit"], 2)
        self.assertEqual(result["group_edges"], 2)
        self.assertEqual(result["edges"], 3)
        self.assertEqual(result["naive_extra_pairs"]["returns_to"], 1)
        self.assertEqual(result["field_links"], 1)
        self.assertEqual(graph, original)

    def test_full_signature_and_artifact_scope(self):
        def anchor(sha, signature, contract=False):
            return group(
                dict(
                    kind="tool",
                    id="contract",
                    contract=contract,
                    module="sample",
                    tool=dict(lineage=dict(jar_sha256=sha, anchor=signature)),
                ),
                {},
            )

        base = anchor("a", "p/T.get:(I)I")
        self.assertNotEqual(base, anchor("b", "p/T.get:(I)I"))
        self.assertNotEqual(base, anchor("a", "p/T.get:(J)I"))
        self.assertNotEqual(base, anchor("a", "p/T.get:(I)I", True))
