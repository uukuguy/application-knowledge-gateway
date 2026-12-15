"""Synthetic scan evidence only. No JAR or external service required."""

from unittest import TestCase

from workbench.artifact_sources import sites, sources
from workbench.explore import Projection


class ArtifactSourcesTests(TestCase):
    def setUp(self):
        self.entry = "a/S.run:()I"
        self.unit = dict(
            entry=self.entry,
            logic_methods=[self.entry, "a/R.get:()I", "a/H.sum:(I)I"],
            readers=["a/R.get:()I"],
        )
        self.report = dict(
            artifacts=[
                dict(id=i, sha256=str(i) * 64, name="same.jar") for i in range(4)
            ],
            classes={"a/" + k: dict(artifact=i) for i, k in enumerate("WSRH")},
            calls=[
                dict(caller="a/W.main:()I", callee=self.entry, offset=1),
                dict(caller=self.entry, callee="a/R.get:()I", offset=2),
                dict(caller=self.entry, callee="a/R.get:(I)I", offset=4),
            ],
            returns={
                self.entry: dict(
                    root=dict(op="static_call", callee="a/H.sum:(I)I", offset=3)
                )
            },
            operand_sources=[
                dict(method=self.entry, x=dict(helper="a/H.sum:(I)I", invoke=3))
            ],
        )

    def test_signature_binding_roles_and_repeated_site(self):
        roles, cross = sources(self.report, self.unit, sites(self.report))
        self.assertEqual(
            [(a["id"], list(r)) for a, r in roles],
            [
                (1, ["主实现候选"]),
                (0, ["调用入口"]),
                (2, ["数据依赖"]),
                (3, ["计算依赖"]),
            ],
        )
        self.assertEqual([s["offset"] for _, _, s in cross], [1, 2, 3])
        self.assertEqual(cross[-1][-1]["basis"], "操作数来源")

    def test_missing_return_or_unresolved_owner(self):
        self.report["returns"].clear()
        roles, _ = sources(self.report, self.unit, sites(self.report))
        self.assertFalse(roles)
        del self.report["classes"]["a/H"]
        _, cross = sources(self.report, self.unit, sites(self.report))
        self.assertEqual(len(cross), 2)

    def test_shared_candidate_and_separate_dependency_views(self):
        nodes = [dict(id=k, kind="jar", label=k, code=k) for k in "WSRH"]
        nodes.extend(
            [
                dict(
                    id="t",
                    kind="tool",
                    label="sum",
                    code="S",
                    operator_kind="calculation",
                    jar_id="S",
                ),
                dict(id="u", kind="unit", label="entry", code="u", scope="draft"),
            ]
        )
        edges = [dict(source=k, target="t", relation="static") for k in "SWRH"]
        edges.extend(
            dict(source=a, target=b, relation="jar_calls")
            for a, b in ["WS", "SR", "RH"]
        )
        edges.append(dict(source="t", target="u", relation="propose"))
        p = Projection(dict(nodes=nodes, edges=edges))
        view = p.view(mode="lineage", focus="S")
        self.assertEqual(view["columns"]["jar"]["items"], list("WSRH"))
        self.assertEqual(view["jar_levels"]["H"], dict(downstream=2))
        self.assertFalse(view["unit_levels"])
        self.assertNotIn("jar_calls", [e["relation"] for e in view["edges"]])
        ego = p.view(mode="ego", focus="S", hops=2)
        self.assertEqual(sum(e["relation"] == "jar_calls" for e in ego["edges"]), 3)
        self.assertEqual(ego["right"]["items"], ["t"])
        self.assertEqual(len(p.view(mode="focus", focus="t")["hub"]["jars"]), 4)
        self.assertFalse(p.view(mode="focus", focus="S")["lineages"])
        self.assertFalse(p.distillation["operators"])
        self.assertFalse(p.distillation["static_calls"])

    def test_scope_excludes_foreign_calls_even_when_both_jars_are_shared(self):
        nodes = [dict(id=k, kind="jar", label=k, code=k) for k in "SR"]
        edges = []
        for scope in ("fixture", "draft"):
            nodes.append(
                dict(
                    id=scope,
                    kind="unit",
                    label=scope,
                    code=scope,
                    scope=scope,
                    derived=dict(report=scope, candidate=1, entry="a/S.run:()I"),
                )
            )
            edges.append(
                dict(source="S", target="R", relation="jar_calls", report=scope)
            )
        p = Projection(dict(nodes=nodes, edges=edges), scope="draft")
        self.assertEqual([e["report"] for e in p.edges], ["draft"])

    def test_delegation_and_ambiguous_helpers(self):
        from workbench.artifact_sources import resolve

        root = self.report["returns"][self.entry]
        call = root["root"]
        root["root"] = dict(op="return_value", children=[call])
        self.assertEqual(
            resolve(self.report, self.unit, dict(call=None))[0]["method"], self.entry
        )
        self.assertIsNone(resolve(self.report, self.unit, dict(call=3))[0])
        self.report["returns"][call["callee"]] = dict(root=dict(op="choose"))
        result, gap = resolve(self.report, self.unit, dict(call=3))
        self.assertFalse(gap)
        self.assertTrue(result["delegated"])
        self.assertEqual(result["artifact"]["id"], 3)
        self.assertIsNone(resolve(self.report, self.unit, dict(call=4))[0])
        root["root"]["children"] = [dict(op="join_text", children=[call, call])]
        # Output shape cannot override the model's boundary decision.
        self.assertEqual(
            resolve(self.report, self.unit, dict(call=None))[0]["method"], self.entry
        )
        self.assertIsNone(resolve(self.report, self.unit, dict(call=3))[0])

    def test_operator_dependency_has_its_own_levels(self):
        nodes = [dict(kind="unit", id="u", scope="draft", code="u", label="unit")]
        edges = []
        for i in "abc":
            nodes.append(
                dict(kind="tool", id=i, label=i, code=i, operator_kind="calculation")
            )
            edges.append(dict(source=i, target="u", relation="propose"))
        edges.extend(
            dict(source=a, target=b, relation="operator_input") for a, b in ("ab", "bc")
        )
        p = Projection(dict(nodes=nodes, edges=edges))
        view = p.view(mode="lineage", focus="b")
        self.assertEqual(
            view["tool_levels"], {"c": {"upstream": 1}, "a": {"downstream": 1}}
        )
        self.assertEqual(view["columns"]["tool"]["items"], list("cba"))
        self.assertNotIn("operator_input", [e["relation"] for e in view["edges"]])
        self.assertEqual(p.view(mode="lineage", focus="u")["tool_levels"], {})
        ego = p.view(mode="ego", focus="c", hops=2)
        self.assertEqual(ego["value_groups"]["down2"], {"b": ["a"]})
        self.assertEqual(
            sum(e["relation"] == "operator_input" for e in ego["edges"]), 2
        )
