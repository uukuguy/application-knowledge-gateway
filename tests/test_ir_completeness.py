from unittest import TestCase
from verification.probes.ir_completeness import branch_evidence, direction_count


class CompletenessTests(TestCase):
    def test_dynamic_coverage_only_adds_to_the_producing_method(self):
        ir = dict(
            clauses=[
                dict(kind="branch", id="id", source=dict(method="entry", offset=20))
            ]
        )
        unit = dict(entry="entry", evidence_methods=["entry", "dependency"])
        base = [dict(branches=[[0, 20, 1, 0], [1, 20, 0, 1]])]
        extra = [dict(branches=[[20, 0, 1]])]
        data = branch_evidence({}, unit, ir, base, extra)
        self.assertEqual(direction_count(data["baseline"]), 1)
        self.assertEqual(direction_count(data["combined"]), 2)
        self.assertEqual(data["combined"][0]["clause"], "id")
        self.assertEqual(branch_evidence({}, unit, ir, [], [])["static_sites"], 1)
        with self.assertRaises(ValueError):
            branch_evidence({}, unit, ir, base, [dict(branches=[[21, 0, 1]])])

    def test_guard_without_threshold_cannot_be_counted(self):
        report = dict(
            operand_sources=[
                dict(method="entry", y=dict(get=1, throw_if_null_or_nonpositive=9))
            ],
            facts={
                "entry": [
                    [2, "jump", "null:7"],
                    [5, "jump", "gt:10"],
                    [9, "operation", "throw"],
                ]
            },
        )
        ir = dict(
            clauses=[
                dict(
                    kind="operand",
                    value=dict(guarded=True),
                    id="id",
                    source=dict(method="entry", offset=20),
                )
            ]
        )
        with self.assertRaisesRegex(ValueError, "missing threshold"):
            branch_evidence(report, dict(entry="entry"), ir, [], [])
