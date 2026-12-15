from unittest import TestCase
from copy import deepcopy

from analyzer.discovery_review import validate


class ReviewTests(TestCase):
    def test_advisory_only_and_exhaustive(self):
        request = dict(items=[dict(id=3)])
        item = dict(
            id=3,
            hypothesis="候选",
            grade="较高",
            axes=["部分"] * 6,
            role="unit",
            basis="调用",
            gap="归属",
            operator=None,
        )
        self.assertEqual(validate(request, dict(items=[item])), [item])
        for rows in (
            [],
            [item, item],
            [dict(item, id=True)],
            [dict(item, executable=True)],
            [dict(item, grade="确定完备")],
            [dict(item, axes=[])],
            [dict(item, role="delete")],
        ):
            with self.assertRaises(ValueError):
                validate(request, dict(items=rows))

    def test_pair_decisions_have_no_merge_authority(self):
        request = dict(items=[dict(id=1)])
        item = dict(id=1, decision="review", basis="作用域不明")
        self.assertEqual(validate(request, dict(items=[item]), pairs=True), [item])
        altered = deepcopy(item)
        altered["decision"] = "merge"
        with self.assertRaises(ValueError):
            validate(request, dict(items=[altered]), pairs=True)

    def test_pair_repeated_ids_are_checked(self):
        sample = dict(items=[dict(id=0, left=3, right=4)])
        pair = dict(id=0, left=3, right=4, decision="distinct", basis="边界有差异")
        self.assertEqual(
            validate(sample, dict(items=[pair]), pairs=True)[0]["decision"], "distinct"
        )
        for change in (dict(left=4), dict(right=False), dict(extra=True)):
            with self.assertRaises(ValueError):
                validate(sample, dict(items=[dict(pair, **change)]), pairs=True)

    def test_runtime_is_additive_and_errors_are_not_numeric_results(self):
        from .discovery_stage import combine, observed

        first = dict(grade="较高", role="unit")
        next_row = dict(grade="低", role="unit", axes=["部分"] * 6)
        summary = combine(first, next_row)
        self.assertEqual(summary["grade"], "较高")
        self.assertTrue(summary["review_required"])
        self.assertEqual(summary["latest"], next_row)
        cases = [dict(outcome="returned", result=x) for x in (0, 1, 0)]
        cases.append(dict(outcome="number", result=None))
        self.assertEqual(
            observed(cases),
            {"正常返回次数": 3, "不同返回值组数": 2, "异常": ["数值解析异常"]},
        )

    def test_review_cannot_transfer_to_another_entry_or_modified_projection(self):
        from workbench.discovery_review import bound, citation

        i = dict(
            audit="a" * 64,
            catalog="b" * 64,
            source_hints=[],
            discovery_review=dict(grade="低"),
        )
        k = dict(
            evidence=[
                citation(i, "A", "r"),
                dict(project="AKG-LLM", ref=i["audit"]),
                dict(project="AKG-Catalog", ref=i["catalog"]),
            ]
        )
        self.assertEqual(bound(i, k, "A", "r"), i["discovery_review"])
        for entry, ref in (("B", "r"), ("A", "v")):
            self.assertIsNone(bound(i, k, entry, ref))
        self.assertIsNone(
            bound(dict(i, discovery_review=dict(grade="极高")), k, "A", "r")
        )
        self.assertIsNone(bound(i, dict(evidence=k["evidence"][:-1]), "A", "r"))


class BoundaryTests(TestCase):
    def test_model_cannot_supply_or_reassign_the_implementation(self):
        from analyzer.operator_boundaries import packet, validate

        evidence = dict(
            formulas=[dict(formula="调用 @5")],
            helper_results=[dict(call=5, formula="若 …")],
        )
        data = packet(dict(catalog={}, items=[dict(id=7, evidence=evidence)]))
        base = dict(
            kind="rule",
            name="结果",
            inputs="输入",
            output="值",
            basis="公式",
            gap="口径",
        )
        a, b = dict(base, id=0), dict(base, id=1)
        rows = validate(data, dict(items=[b, a]))
        self.assertEqual([(x["unit"], x["call"]) for x in rows], [(7, None), (7, 5)])
        self.assertEqual(rows[1]["formula"], "若 …")
        for bad in (
            [a],
            [a, a],
            [a, dict(b, id=True)],
            [a, dict(b, call=9)],
            [a, dict(b, kind="publish")],
            [a, dict(b, formula="替换")],
        ):
            with self.assertRaises(ValueError):
                validate(data, dict(items=bad))

    def test_boundary_attachment_requires_the_cited_baseline(self):
        from workbench.discovery_review import bound, citation

        base = dict(
            audit="base",
            catalog="catalog",
            source_hints=[],
            discovery_review=dict(grade="低"),
        )
        doc = dict(
            evidence=[
                citation(base, "entry", "report"),
                dict(project="AKG-LLM", ref="base"),
                dict(project="AKG-Catalog", ref="catalog"),
            ]
        )
        extra = dict(
            base="base",
            entry="entry",
            report="report",
            audit="review",
            boundaries=[dict(name="原始模型意见")],
        )
        self.assertEqual(
            bound(dict(base, boundary_review=extra), doc, "entry", "report")[
                "boundaries"
            ],
            extra["boundaries"],
        )
        for key in ("entry", "report", "base"):
            mismatched = dict(base, boundary_review=dict(extra, **{key: "other"}))
            self.assertEqual(
                bound(mismatched, doc, "entry", "report"), base["discovery_review"]
            )
