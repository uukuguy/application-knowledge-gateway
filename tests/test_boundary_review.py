"""Synthetic review controls. Never call a model or change draft classifications."""

from unittest import TestCase
from analyzer.boundary_review import (
    branch_counts,
    contrasts,
    delegated,
    fallback_offsets,
    inspect,
)


class BoundaryReviewTests(TestCase):
    def test_fallback_requires_alternatives_inside_calculation(self):
        choice = dict(
            op="choose",
            offset=7,
            children=[dict(op="is_empty"), dict(op="call"), dict(op="array_index")],
        )
        self.assertEqual(list(fallback_offsets(choice)), [])
        calc = dict(op="subtract", children=[choice, dict(op="literal")])
        self.assertEqual(list(fallback_offsets(calc)), [7])
        choice["children"][2] = choice["children"][1]
        self.assertEqual(list(fallback_offsets(calc)), [])

    def test_exact_method_and_witnesses(self):
        unit = dict(evidence_methods=["caller", "callee"])
        case = dict(
            path_checked=True, branches=[[0, 20, 8, 8], [1, 20, 1, 0], [1, 21, 0, 3]]
        )
        self.assertEqual(
            branch_counts(unit, [case, dict(case, path_checked=False)], "callee", [20]),
            [dict(offset=20, jumped=1, fall_through=0)],
        )
        self.assertEqual(branch_counts(unit, [case], "unknown", [20]), [])

    def test_only_direct_return_is_a_delegate(self):
        call = dict(op="static_call", offset=17)
        self.assertEqual(delegated(dict(op="return_value", children=[call])), call)
        self.assertIsNone(
            delegated(
                dict(op="return_value", children=[dict(op="abs", children=[call])])
            )
        )

    def test_contrasts_ignore_failures_and_ambiguous_arguments(self):
        case = dict(
            path_checked=True,
            params=[],
            outcome="returned",
            result=0,
            reads=[[[4], 1, 0]],
            arguments=[[7, 0, 0], [7, 1, 0]],
        )
        changed = dict(
            case, result=1, reads=[[[4], 1, 1]], arguments=[[7, 0, 0], [7, 1, 1]]
        )
        self.assertEqual(
            list(contrasts([case, changed], 7)),
            [dict(cases=[0, 1], changed_parameter=1, same_result=False)],
        )
        self.assertEqual(list(contrasts([case, changed]))[0]["changed_read"], [4])
        alternate = dict(case, reads=[[[5], 1, 0]])
        self.assertTrue(list(contrasts([case, alternate]))[0]["same_result"])
        for invalid in (
            dict(outcome="guard"),
            dict(path_checked=False),
            dict(params=[2]),
            dict(arguments=[[7, 1, 1], [7, 1, 0], [7, 0, 0]]),
            dict(arguments=[[7, 1, 1]]),
        ):
            self.assertEqual(list(contrasts([case, dict(changed, **invalid)], 7)), [])

    def test_reject_foreign_trial(self):
        with self.assertRaisesRegex(ValueError, "unbound"):
            inspect({}, {}, {"report": "foreign"}, {})

    def test_paired_inputs_only_add_synthetic_evidence(self):
        from akg.knowledge import digest
        from analyzer.boundary_review import comparison_inputs

        entry = "private/Private.run:()I"
        helper = "private/Private.decide:()I"
        root = dict(
            op="return_value",
            children=[dict(op="static_call", offset=12, callee=helper)],
        )
        report = dict(
            package_sha256="fixture",
            units=[dict(entry=entry, evidence_methods=[entry, helper])],
            returns={
                entry: dict(root=root),
                helper: dict(root=dict(op="choose", offset=8)),
            },
        )
        request = dict(
            catalog={},
            items=[
                dict(
                    id=0,
                    evidence=dict(
                        formulas=[dict(formula="调用 @12")],
                        helper_results=[dict(call=12, formula="条件")],
                    ),
                )
            ],
        )
        case = dict(
            path_checked=True,
            outcome="returned",
            params=[],
            reads=[],
            result=0,
            arguments=[[12, 0, 0]],
            branches=[[1, 8, 1, 0]],
        )
        trial = dict(
            report=digest(report),
            package="fixture",
            production_verified=False,
            units=[
                [
                    case,
                    dict(
                        case, result=1, arguments=[[12, 0, 1]], branches=[[1, 8, 0, 1]]
                    ),
                ]
            ],
        )
        control, observed = comparison_inputs(report, request, trial)
        self.assertNotIn("private/", str(observed))
        self.assertEqual(control["items"][0]["delegates"], 12)
        self.assertNotIn("synthetic", observed["items"][0])
        evidence = observed["items"][1].pop("synthetic")
        self.assertEqual(observed, control)
        self.assertEqual(
            evidence["branches"], [dict(offset=8, jumped=1, fall_through=1)]
        )
        self.assertEqual(evidence["entry_result_pairs"][0]["changed_parameter"], 0)
