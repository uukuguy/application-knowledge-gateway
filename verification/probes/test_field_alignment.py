"""Only fixed synthetic records. Exercise the static/observed boundary without fetching data."""

from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from akg.knowledge import digest
from analyzer.field_alignment import Reference, align
from analyzer.reader_usage import replay, usage
from analyzer.store import project
from workbench.reader_usage import panels
from workbench.scan import binding, graph_evidence, view_for
from .field_trials import change, collect, trial
from .local_fields import compare as local_control
from .test_sources import SyntheticServices


class AnonymousFields(SyntheticServices, TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.root = root = Path(temporary.name)
        cls.report, cls.profile, cls.snapshot, (cls.fit, cls.held), _ = collect(root)
        cls.report_path = root / "report.json"
        cls.report_path.write_text(json.dumps(cls.report))

    def compare(self, fit=None, held=None, snapshot=None):
        return align(
            self.profile, snapshot or self.snapshot, fit or self.fit, held or self.held
        )

    def test_replay_without_approved_strings_or_semantics(self):
        package = self.root / "states.json"
        sha = self.report["package_sha256"]
        result = replay(self.report_path, package, sha)
        self.assertEqual(result, self.profile)
        self.assertFalse(
            result["semantics_verified"] or result["executable"] or result["published"]
        )
        self.assertEqual(
            (len(result["readers"]), len(result["selector_shapes"])), (11, 1)
        )
        columns = [c for r in result["readers"] for c in r["columns"]]
        self.assertEqual((len(columns), sum(len(c["uses"]) for c in columns)), (26, 37))
        (gap,) = result["gaps"]
        self.assertEqual(gap["reason"], "no_direct_column")
        self.assertEqual(len(gap["dependencies"]), 4)
        (shape,) = result["selector_shapes"]
        self.assertEqual(
            [shape[x] for x in ("predicate", "condition", "projection")], ["eq", 1, 0]
        )
        row = next(r for r in result["readers"] if r["ref"] == shape["reader"])
        self.assertEqual(row["sites"], shape["path"][1:])
        self.assertEqual(
            {u["parse"] for u in row["columns"][2]["uses"]}, {"int32", "int64"}
        )
        for c in columns:
            for use in c["uses"]:
                self.assertNotIn("code", use)
                self.assertNotIn("unit", use)
                self.assertNotIn("field", use)
                self.assertEqual(
                    self.report["calls"][use["path"][0]]["caller"], use["entry"]
                )

    def test_wrong_package_and_edited_report_do_not_replay(self):
        with self.assertRaises(ValueError):
            replay(self.report_path, self.root / "states.json", "f" * 64)
        changed = deepcopy(self.report)
        changed["operand_sources"][0]["x"]["column"] = 1
        path = self.root / "edited.json"
        path.write_text(json.dumps(changed))
        with self.assertRaises(ValueError):
            replay(path, self.root / "states.json", self.report["package_sha256"])
        changed = deepcopy(self.report)
        changed["operand_sources"][0]["x"]["source"] += 1
        with self.assertRaises(ValueError):
            usage(changed)

    def test_real_java_outputs_and_negative_controls_without_row_contracts(self):
        with (
            TemporaryDirectory() as root,
            patch("verification.probes.fixture.contracts", side_effect=AssertionError),
            patch(
                "verification.goas.evaluation.sets.contracts",
                side_effect=AssertionError,
            ),
        ):
            checked = trial(Path(root))
        self.assertEqual(checked["ordered_cases"], 8)
        self.assertEqual(
            set(checked["controls"].values()),
            {
                "ambiguous",
                "no_joint_match",
                "holdout_disagrees",
            },
        )
        self.assertEqual(checked["sample"], self.compare())

    def test_no_rows_or_identifiers_in_result(self):
        result = self.compare()
        self.assertEqual((result["marginal_matches"], result["joint_matches"]), (2, 1))
        self.assertFalse(
            result["independent_reference_verified"] or result["semantics_verified"]
        )
        for w in (self.fit, self.held):
            self.assertNotIn(w.observed[0][0], repr(w))
            for row in w.observed:
                self.assertNotIn(row[0], json.dumps(result))

    def test_reference_order_is_irrelevant_but_key_associations_matter(self):
        def reverse(w):
            ref = w.references[0]
            return replace(
                w,
                references=(
                    Reference(
                        ref.object_ref,
                        ref.fields[::-1],
                        tuple(row[::-1] for row in reversed(ref.rows)),
                    ),
                ),
            )

        result = self.compare(reverse(self.fit), reverse(self.held))
        self.assertEqual(result, self.compare())
        bad = change(self.fit, lambda row: (*row[:3], row[0]))
        self.assertEqual(self.compare(bad)["status"], "no_joint_match")

    def test_ambiguous_objects_are_not_ranked_by_labels(self):
        snapshot = deepcopy(self.snapshot)
        other = deepcopy(snapshot["objects"][0])
        other.update(id="alias", label="同名候选", ref=digest("second"))
        for col in other["columns"]:
            col["ref"] = digest(["alias", col["ref"]])
        snapshot["objects"].append(other)

        def extend(w):
            ref = Reference(
                other["ref"],
                tuple((c["ref"], "raw") for c in other["columns"]),
                w.references[0].rows,
            )
            return replace(
                w, projection=digest(snapshot), references=(*w.references, ref)
            )

        result = self.compare(extend(self.fit), extend(self.held), snapshot)
        self.assertEqual((result["status"], result["joint_matches"]), ("ambiguous", 2))
        self.assertEqual(result["bindings"], [])

    def test_ties_do_not_use_the_second_batch_to_pick_a_column(self):
        fit = change(self.fit, lambda row: (row[3], *row[1:]))
        result = self.compare(fit)
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["selectors"], [])
        self.assertEqual(result["bindings"], [])

    def test_repeated_and_changed_keys_or_revisions(self):
        for bad in (
            self.fit,
            replace(self.held, reader=digest("other")),
            replace(self.held, projection=digest("other")),
            replace(self.held, report=digest("other")),
            replace(self.held, references=()),
            replace(self.held, references=self.held.references * 2),
            change(self.held, lambda row: (row[0], self.fit.observed[0][0], *row[2:])),
        ):
            with self.assertRaises(ValueError):
                self.compare(held=bad)
        with self.assertRaises(ValueError):
            self.compare(snapshot=dict(self.snapshot, contract=digest("changed")))

    def test_incomplete_and_low_variation_samples(self):
        def partial(w):
            return replace(w, observed=tuple(row[:2] for row in w.observed))

        p = self.compare(partial(self.fit), partial(self.held))
        self.assertEqual(p["gaps"], [dict(position=2, reason="not_observed")])
        self.assertEqual(len(p["selectors"]), 1)
        for varying in [0, 1]:
            w = partial([self.fit, self.held][varying])
            changed = replace(w, observed=tuple((k, "110") for k, v in w.observed))
            changed = change(changed, lambda row: (*row[:3], "110"))
            windows = [partial(self.fit), partial(self.held)]
            windows[varying] = changed
            result = self.compare(*windows)
            self.assertEqual(
                result["status"],
                ["insufficient_variation", "holdout_no_variation"][varying],
            )
            self.assertFalse(result["bindings"] or result["selectors"])

    def test_parse_width_conflicts_are_scoped_to_actual_uses(self):
        def alter(w, p):
            def edit(row, j):
                return tuple(
                    "2147483648" if i == j and row[i] == w.observed[0][p] else v
                    for i, v in enumerate(row)
                )

            return change(
                replace(w, observed=tuple(edit(row, p) for row in w.observed)),
                lambda row: edit(row, {1: 3, 2: 2}[p]),
            )

        first = self.compare(held=alter(self.held, 2))
        self.assertEqual(len(first["selectors"]), 1)
        self.assertEqual([c["parse"] for c in first["incompatible_uses"]], ["int32"])
        second = self.compare(held=alter(self.held, 1))
        self.assertEqual(len(second["incompatible_uses"]), 1)
        self.assertEqual(second["selectors"], [])

    def test_sample_budget_and_unresolvable_cells(self):
        rows = self.fit.observed
        for bad in (
            (),
            rows * 7,
            (("a",) * 7,),
            (("a", " ", "b"),),
            (("a", "b", "c" * 257),),
            (("a", "b"), rows[1]),
            ((False, "b", "c"),),
        ):
            with self.assertRaises(ValueError):
                self.compare(replace(self.fit, observed=bad))

    def test_invalid_representations_and_conflicting_code_views(self):
        snapshot = deepcopy(self.snapshot)
        obj = snapshot["objects"][0]
        field = obj["columns"][3]

        def decode(w, value):
            r = w.references[0]
            ref = replace(
                r,
                fields=(*r.fields, (field["ref"], "dictionary_integer")),
                rows=tuple((*row, value) for row in r.rows),
            )
            return replace(w, references=(ref,), projection=digest(snapshot))

        with self.assertRaises(ValueError):
            self.compare(decode(self.fit, "3"), decode(self.held, "4"), snapshot)
        field["reference"] = "code"
        for first, last in [("3", "4"), ("abc", "abc")]:
            with self.assertRaises(ValueError):
                self.compare(decode(self.fit, first), decode(self.held, last), snapshot)
        self.assertEqual(
            self.compare(decode(self.fit, "3"), decode(self.held, "3"), snapshot)[
                "status"
            ],
            "sample_candidate",
        )

    def test_catalog_control_uses_only_declared_views_and_no_new_reads(self):
        sample = self.read("alternating_view", with_catalog=True)
        self.assertEqual(self.executed, ["line", "lookup"])
        self.assertFalse(
            set(self.scope) & {"discover_gateway", "describe_gateway_contract"}
        )
        checked = local_control(self.profile, sample)
        self.assertNotIn("opaque-", json.dumps(checked))
        self.assertFalse(checked["actual_bus_observed"] or checked["executable"])
        cases = checked["comparisons"]
        self.assertEqual(cases["contiguous"]["status"], "insufficient_variation")
        self.assertEqual(cases["alternating"]["status"], "control_match")
        self.assertEqual(
            cases["alternating"]["bindings"][1]["form"], "dictionary_integer"
        )
        self.assertEqual(cases["raw_codes"]["bindings"][1]["form"], "raw")
        self.assertEqual(cases["changed_encoding"]["status"], "holdout_disagrees")
        self.assertFalse(cases["changed_encoding"]["bindings"])
        ambiguous = local_control(
            self.profile, self.read("identical_view", with_catalog=True)
        )
        self.assertEqual(ambiguous["comparisons"]["alternating"]["status"], "ambiguous")
        with self.assertRaises(ValueError):
            local_control(self.profile, self.read("alternating_view"))

    def test_graph_and_ast_do_not_borrow_other_entry_columns_or_other_tool_revisions(
        self,
    ):
        report = self.report
        ref = digest(report)
        (shape,) = self.profile["selector_shapes"]
        entry = shape["entry"]
        units = {u["entry"]: u for u in report["units"]}
        namespace = "field-trial"
        doc = project(report, units[entry], namespace, {})
        key = digest([namespace, entry, ref])[:32]
        imported = (
            ref,
            units,
            dict(scan_report=report, audit=digest("check"), entry_ids={entry: 0}),
        )
        bound = binding(key, doc, imported)
        _, proof = graph_evidence(doc, imported, bound)
        ast = view_for(report, units[entry], ref, {}, doc["knowledge"], review=True)
        self.assertEqual(proof["reader_usage"], ast["derived"]["reader_usage"])
        self.assertNotIn("operator_review", proof)
        (reader,) = proof["reader_usage"]["readers"]
        self.assertEqual(reader["other_positions"], [2])
        self.assertEqual([c["position"] for c in reader["columns"]], [0, 1])
        self.assertEqual(
            {v["entry"] for c in reader["columns"] for v in c["own"]}, {entry}
        )
        self.assertTrue(reader["columns"][0]["related"])
        self.assertFalse(
            any(v["entry"] == entry for c in reader["columns"] for v in c["related"])
        )
        self.assertFalse(panels(report, digest("wrong")))
        wrong = deepcopy(doc)
        wrong["logic_ir"]["tools"][0]["revision"] = digest("changed")
        self.assertIsNone(binding(key, wrong, imported))
        missing = deepcopy(report)
        missing["operand_sources"][0]["x"]["source"] += 1
        self.assertFalse(panels(missing, digest(missing)))
