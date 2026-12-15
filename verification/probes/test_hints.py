"""Blind, replayable trial inputs. No network, auth profile or external artifacts."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from analyzer import (
    argument_flow,
    grounding,
    metrics,
    name_scope,
    runtime_evidence,
    semantic,
)
from analyzer.contextual import digest, project_catalog
from analyzer.field import encode
from analyzer.logic_evidence import Evidence, counts
from analyzer.store import save
from verification.goas.evaluation.lineage import abstain, offline_audit
from .contrast import compare, accumulate
from workbench.drafts import Drafts
from .fixture import Fixture, ENTRIES
from .hints import project
from .install import install
from .run import synthetic
from .thresholds import experiment as threshold_experiment
from workbench import argument_evidence, decision_cases, thresholds, operation_scope
from . import argument_links, decisions


class RuntimeInputs(TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.base = Path(temp.name)
        cls.env = env = Fixture(cls.base)
        cls.records = list(
            synthetic(dict.fromkeys((5, 6, 7), env), group_arguments=True)
        )
        cls.summary = project(env, cls.records)
        cls.data = semantic.contextual_data(env.report, "", True)
        metrics.attach(env.report, env.catalog, env.inputs, cls.data)
        grounding.prepare(env.report, cls.data, env.catalog, env.inputs)
        cls.ids = {
            entry: i
            for i, u in enumerate(env.report["units"])
            for entry, method in ENTRIES.items()
            if u["entry"] == method
        }

    def attach(self, data, value, masked=True):
        env = self.env
        runtime_evidence.attach(
            env.report, env.catalog, env.inputs, data, value, digest(value), masked
        )

    def test_cumulative_coverage_and_missing_direction(self):
        from .accumulation import exercise

        result = exercise(self.env, self.summary, self.records)
        self.assertEqual(
            [r["directions"] for r in result["rounds"]], [0, 18, 21, 24, 25, 25]
        )
        self.assertEqual(result["followup"]["both"], 13)
        self.assertEqual(result["followup"]["single_argument_pairs"], 5)
        self.assertGreaterEqual(result["followup"]["same_result_different_reads"], 2)
        self.assertEqual(result["structure"], {"较高": 10})
        self.assertEqual(result["catalog_only"], {"未评估": 10})
        self.assertEqual(result["with_contract"], {"较高": 9, "未评估": 1})
        self.assertEqual(result["missing"][0]["unit"], self.ids["channels"])
        self.assertTrue(all(r["clauses"] == 81 for r in result["rounds"]))

    def test_observations_never_replace_static_or_cross_scopes(self):
        env = self.env
        ledger = Evidence(env.report, env.catalog, env.inputs)
        sha = digest(self.summary)
        refs = ledger.validate(self.summary, sha)
        i = self.ids["balance"]
        prior = ledger.snapshot()
        chosen = [x for x in refs if x[:2] == (i, 1)]
        ledger.add(self.summary, sha, chosen)
        snap = ledger.snapshot()
        self.assertEqual(counts(snap)["directions"], 1)
        self.assertEqual(prior["units"][i]["logic"], snap["units"][i]["logic"])
        ledger.add(self.summary, sha, [])
        self.assertEqual(ledger.snapshot(), snap)
        for field in ("report", "check", "package"):
            bad = dict(self.summary, **{field: "a" * 64})
            with self.assertRaises(ValueError):
                ledger.add(bad, digest(bad))
        with self.assertRaises(ValueError):
            ledger.add(self.summary, sha, [refs[0], (i, 999, sha)])
        self.assertEqual(ledger.snapshot(), snap)
        snap["units"][i]["logic"]["clauses"].clear()
        self.assertEqual(
            ledger.snapshot()["units"][i]["logic"], prior["units"][i]["logic"]
        )
        ledger.add(self.summary, sha, [x for x in refs if x[:2] == (i, 0)])
        self.assertEqual(counts(ledger.snapshot())["both"], 1)

    def test_contradictory_trace_requires_same_schedule_and_preserves_both(self):
        env = self.env
        i = self.ids["balance"]
        changed = deepcopy(self.summary)
        changed["units"][i][0]["branches"][0][2:] = [1, 0]
        for pinned in (True, False):
            ledger = Evidence(env.report, env.catalog, env.inputs)
            before = ledger.snapshot()
            for trial in (self.summary, changed):
                sha = digest(trial)
                refs = ledger.validate(trial, sha)
                ledger.add(
                    trial,
                    sha,
                    [x for x in refs if x[:2] == (i, 0)],
                    plan=digest("fixed") if pinned else None,
                )
            snap = ledger.snapshot()
            self.assertEqual(counts(snap)["conflicts"], int(pinned))
            self.assertEqual(counts(snap)["samples"], 2)
            self.assertEqual(snap["units"][i]["review_required"], pinned)
            self.assertEqual(snap["units"][i]["logic"], before["units"][i]["logic"])

    def test_no_history_no_partial_trials_no_mismatched_results(self):
        for mutation in [
            lambda records: records[0].update(source={"kind": "sqlite_snapshot"}),
            lambda records: records[0].update(observer="a" * 64),
            lambda records: records[0].update(report="b" * 64),
            lambda records: records[0].update(operator={}),
            lambda records: records.pop(),
            lambda records: records[0]["cases"].pop(),
            lambda records: records[0]["cases"][0].update(
                status="different", original_matches=False
            ),
            lambda records: records[0]["cases"][0].update(params=["arbitrary"]),
        ]:
            rows = deepcopy(self.records)
            mutation(rows)
            with self.assertRaises(ValueError):
                project(self.env, rows)

    def test_closed_projected_vocabulary_and_site_checks(self):
        data = deepcopy(self.data)
        self.attach(data, self.summary)
        self.assertEqual(
            [x["allow_title"] for x in data["candidates"]],
            [x["allow_title"] for x in self.data["candidates"]],
        )
        self.assertEqual(
            [len(u) for u in self.summary["units"]], [3, 3, 4, 2, 2, 4, 2, 5, 2, 5]
        )
        self.assertEqual(
            sum(t["path_checked"] for rows in self.summary["units"] for t in rows), 32
        )
        a, b, c = self.summary["units"][self.ids["balance"]]
        self.assertEqual((a["result"], b["result"], c["result"]), (0, 0, None))
        self.assertEqual((len(a["reads"]), len(b["reads"]), len(c["reads"])), (2, 1, 1))
        with self.assertRaises(ValueError):
            self.attach(deepcopy(self.data), self.summary, False)
        for mutation in [
            lambda x: x.update(production_verified=True),
            lambda x: x.update(source="sqlite_snapshot"),
            lambda x: x.update(check="9" * 64),
            lambda x: x.update(package="9" * 64),
            lambda x: x["units"].pop(),
            lambda x: x["units"][0][0].update(synthetic_result="sample"),
            lambda x: x["units"][0][0].update(result=True),
            lambda x: x["units"][0][0].update(result=2),
            lambda x: x["units"][0][0]["reads"][0][0].pop(0),
            lambda x: x["units"][0][0]["branches"][0].__setitem__(1, 999),
            lambda x: x["units"][2][0]["callbacks"][0].__setitem__(2, 999),
            lambda x: x["units"][2][0].update(params=[500]),
            lambda x: x["units"][3][0].update(path_checked=False),
            lambda x: x["units"][3][0]["steps"][0].__setitem__(1, 54),
            lambda x: x["units"][3][0]["steps"][0].__setitem__(2, "fold"),
            lambda x: x["units"][4][0]["steps"][0].__setitem__(3, 1),
            lambda x: x["units"][2][3]["steps"].clear(),
            lambda x: x["units"][2][0]["steps"].pop(),
            lambda x: x["units"][7][0]["steps"].clear(),
            lambda x: x["units"][7][0]["arguments"].pop(),
        ]:
            bad = deepcopy(self.summary)
            mutation(bad)
            with self.assertRaises(ValueError):
                self.attach(deepcopy(self.data), bad)

    def test_bounded_threshold_round_trip_and_stale_controls(self):
        env = self.env
        j = self.ids["heavy"]
        unit = env.report["units"][j]
        checks = metrics.verify(env.report, env.catalog, env.inputs)
        operands = thresholds.fields(checks)
        plan = thresholds.derive(env.report, unit, operands)
        self.assertEqual(plan["equality"], [18, 20])
        self.assertTrue(plan["accepts_below_reference"] and plan["includes_equality"])
        self.assertEqual(
            [r["x"] for r in plan["cases"] if r["selected"] and abs(r["x"]) < 20],
            [-19, -18, 18, 19],
        )
        for field, value in (
            ("unit", "kV"),
            ("column", 42),
            ("identity", "other"),
            ("path", [999]),
        ):
            altered = deepcopy(operands)
            next(
                m
                for m in altered
                if m["method"] == unit["entry"] and m["operand"] == "x"
            )[field] = value
            self.assertIsNone(thresholds.derive(env.report, unit, altered))
        for op in ("le", "gt", "ne"):
            changed = deepcopy(env.report)
            changed["returns"][unit["entry"]]["root"]["children"][0]["children"][0][
                "op"
            ] = op
            self.assertIsNone(thresholds.derive(changed, unit, operands))
        item = next(r for r in self.records if r["entry"] == unit["entry"])
        proof = threshold_experiment(env)
        self.assertEqual(len(proof["trials"]), len(plan["cases"]))

        def display(value):
            return thresholds.receipt(
                dict(item, threshold_experiment=value), env.report, unit, checks
            )

        self.assertEqual(display(proof), dict(plan, revision=digest(proof)))
        for mutate in (
            lambda t: t.update(observer="0" * 64),
            lambda t: t.update(executable=True),
            lambda t: t.update(report="0" * 64),
            lambda t: t["trials"].reverse(),
            lambda t: t["trials"].pop(),
            lambda t: t["trials"][0].update(selected=False),
            lambda t: t["trials"][0].update(jumped=True),
        ):
            corrupt = deepcopy(proof)
            mutate(corrupt)
            self.assertIsNone(display(corrupt))

    def test_narrower_reader_requires_the_same_bound_flow_and_an_earlier_argument(self):
        from analyzer.distill import predicates as screen
        from workbench.predicate_use import consumers

        env = self.env
        analysis = screen(env.report, env.catalog, env.inputs)
        (usage,) = analysis["consumers"]
        (shared,) = usage["narrower"]
        self.assertEqual(shared["integer_path"], [16, 13, 6, 36, 20])
        self.assertEqual(shared["long_path"], [17, 5, 36, 20])
        self.assertEqual(shared["code"], "GOAS.ACTIVE_FLOW")
        check = metrics.verify(env.report, env.catalog, env.inputs)
        for key, value in (
            ("unit", "kV"),
            ("field", "其他"),
            ("code", "OTHER.MW"),
            ("identity", "other"),
            ("column", 1),
            ("key", 1),
            ("path", [6, 39, 19]),
            ("operand", "x"),
        ):
            changed = deepcopy(check)
            (producer,) = [
                p for p in changed["pairs"] if p["method"] == ENTRIES["flow"]
            ]
            producer["y"][key] = value
            (changed_use,) = consumers(env.report, changed, analysis["candidates"])
            self.assertEqual(changed_use["narrower"], [])
        changed = deepcopy(check)
        changed["values"][-1]["dependencies"] = []
        (changed_use,) = consumers(env.report, changed, analysis["candidates"])
        self.assertEqual(changed_use["narrower"], [])
        self.assertEqual(list(consumers(env.report, check, [])), [])

    def test_scalar_evidence_is_stricter_than_a_matching_ratio(self):
        from analyzer.distill import predicates as screen
        from workbench import observations, scalar_predicate
        from .predicates import experiment, observe
        from .guard import Stopped

        env = self.env
        unit = env.report["units"][self.ids["heavy"]]
        checks = metrics.verify(env.report, env.catalog, env.inputs)
        checks["revision"] = digest(checks)
        result = screen(env.report, env.catalog, env.inputs)
        self.assertEqual(result["units"], 10)
        (candidate,) = result["candidates"]
        (use,) = result["consumers"]
        self.assertEqual(use["producer"], unit["entry"])
        self.assertEqual(use["consumer"], ENTRIES["risk"])
        self.assertEqual(use["comparison"], candidate["revision"])
        self.assertEqual(
            (use["site"], use["parameter"], use["transform"]), (17, 1, "nonempty")
        )
        self.assertFalse(use["early_exit_verified"] or use["executable"])
        self.assertEqual(candidate["definition"]["factors"], [10, 9])
        self.assertEqual(candidate["roles"]["x"]["code"], "GOAS.ACTIVE_FLOW")
        self.assertEqual(candidate["roles"]["y"]["code"], "GOAS.RATED_POWER")
        self.assertEqual(candidate["max_magnitude"], "922337203685477580")
        self.assertFalse(candidate["published"] or candidate["executable"])
        for role, key, value in [
            ("y", "unit", "kV"),
            ("x", "column", 7),
            ("y", "identity", "other"),
            ("x", "operand", "y"),
            ("y", "path", []),
            ("x", "field", ""),
        ]:
            altered = deepcopy(checks)
            altered["pairs"][0][role][key] = value
            self.assertIsNone(scalar_predicate.recover(env.report, unit, altered))
        renamed = deepcopy(checks)
        renamed["pairs"][0]["x"]["code"] = "OTHER"
        other = scalar_predicate.recover(env.report, unit, renamed)
        self.assertNotEqual(other["predicate"], candidate["predicate"])

        with self.assertRaisesRegex(Stopped, "stale numeric witness"):
            observe(env, candidate, dict(x="1", y="0", outcome="guard"))
        actual, proof = experiment(env)
        self.assertEqual(candidate, actual)
        base = next(r for r in self.records if r["entry"] == unit["entry"])
        boundary = threshold_experiment(env)
        record = dict(base, threshold_experiment=boundary, predicate_experiment=proof)
        ir = next(
            u["logic"]
            for u in env.program["units"]
            if u["logic"]["entry"] == unit["entry"]
        )

        def display(item):
            return observations.project([item], env.report, unit, ir, checks)

        (row,) = display(record)
        self.assertNotIn("operator", row)
        self.assertNotIn(
            "predicate_examples", display(dict(base, threshold_experiment=boundary))[0]
        )
        sample = row["predicate_examples"]
        self.assertEqual(len(sample["cases"]), 21)
        double_errors = [r["stop"] for r in sample["cases"] if r["x"] == str(2**63)]
        self.assertEqual(
            double_errors,
            ["value_range", "missing", "nonpositive", "nonpositive", "reference_range"],
        )
        self.assertEqual(sum(t["outcome"] == "exact" for t in sample["cases"]), 8)
        self.assertEqual(
            sum(t.get("unbounded") != t.get("selected") for t in sample["cases"]), 4
        )
        for bad in (
            dict(record, predicate_examples=sample),
            dict(base, predicate_experiment=proof),
            dict(record, report="f" * 64),
            dict(record, source={"kind": "sqlite_snapshot"}),
            dict(record, operator={}),
        ):
            self.assertEqual(display(bad), [])
        for mutate in (
            lambda p: p.update(revision="0" * 64),
            lambda p: p.update(module="0" * 64),
            lambda p: p.update(observer="0" * 64),
            lambda p: p.update(executable=True),
            lambda p: p.update(published=True),
            lambda p: p["trials"].reverse(),
            lambda p: p["trials"].pop(),
            lambda p: p["trials"][0].update(selected=True),
            lambda p: p["trials"][0].update(accepted=False),
            lambda p: p["trials"][1].update(receipt=p["trials"][0]["receipt"]),
        ):
            altered = deepcopy(record)
            mutate(altered["predicate_experiment"])
            self.assertEqual(display(altered), [])
        self.assertEqual(display(record), [row])

        from .predicate_use import experiment as check_use

        usage = check_use(env, candidate, proof)
        complete = dict(record, predicate_use_experiment=usage)
        (fresh,) = display(complete)
        self.assertNotIn("usage", sample)
        self.assertNotIn("operator", fresh)
        projected = fresh["predicate_examples"]["usage"]
        self.assertEqual(projected["binding"], use)
        self.assertEqual(projected["revision"], digest(usage))
        cases = {t["key"]: t for t in projected["cases"]}
        self.assertEqual(len(cases), 16)
        self.assertEqual(sum(v["hidden_failure"] for v in cases.values()), 5)
        self.assertEqual(cases["guard_before_decision"]["stop"], "producer")
        self.assertEqual(cases["narrow_input"]["producer"], "returned")
        self.assertEqual(cases["narrow_input"]["stop"], "before")
        self.assertEqual(cases["late_argument"]["stop"], "after")
        self.assertEqual(cases["zero_replaced"]["stop"], "none")
        self.assertEqual(cases["absent_after_hit"]["compared"], 1)
        self.assertEqual(cases["unused_invalid"]["compared"], 0)
        self.assertEqual(cases["repeat"]["compared"], 2)
        self.assertEqual(cases["prior_failure"]["producer"], "guard")
        self.assertEqual(cases["prior_failure"]["consumer"], "number")
        for mutate in (
            lambda p: p.update(observer="f" * 64),
            lambda p: p.update(binding="f" * 64),
            lambda p: p.update(predicate_trial="f" * 64),
            lambda p: p.update(executable=True),
            lambda p: p.update(published=True),
            lambda p: p["trials"].reverse(),
            lambda p: p["trials"].pop(),
            lambda p: p["trials"][0].update(point="0" * 64),
            lambda p: p["trials"][2]["result"].update(compared=True),
            lambda p: p["trials"][5]["result"].update(hidden_failure=False),
            lambda p: p["trials"][0].update(receipt=p["trials"][1]["receipt"]),
        ):
            altered = deepcopy(complete)
            mutate(altered["predicate_use_experiment"])
            self.assertEqual(display(altered), [])
        for field in ("predicate_experiment", "threshold_experiment"):
            bad = deepcopy(complete)
            bad.pop(field)
            self.assertEqual(display(bad), [])
        self.assertEqual(display(record), [row])
        self.assertEqual(display(complete), [fresh])

    def test_pure_magnitude_function_does_not_silently_widen_java_arithmetic(self):
        from .akg_scaled_predicate import compare_magnitude as compare

        for x in (-18, 18):
            self.assertTrue(compare(x, 20, 10, "ge", 9))
            self.assertFalse(compare(x, 20, 10, "gt", 9))
            self.assertTrue(compare(x, 20, 10, "le", 9))
            self.assertFalse(compare(x, 20, 10, "lt", 9))
        x = (2**63 - 1) // 20 + 1
        self.assertTrue(compare(x, 20, 10, "ge", 9))
        with self.assertRaises(OverflowError):
            compare(x, 20, 20, "ge", 18)
        for v in (-(2**63), 2**63 - 1):
            with self.assertRaises(OverflowError):
                compare(v, 1, 10, "ge", 9)
        for i, wrong in [
            (0, True),
            (0, "1"),
            (0, 2**63),
            (0, -(2**63) - 1),
            (1, None),
            (1, 0),
            (1, -1),
            (1, 2**31),
            (1, 1.0),
            (2, 0),
            (2, True),
            (2, 1000000),
            (3, "eq"),
            (3, []),
            (4, -1),
        ]:
            args = [18, 20, 10, "ge", 9]
            args[i] = wrong
            with self.assertRaises(ValueError):
                compare(*args)

    def test_decision_grid_binds_slots_units_and_signed_absolute_value(self):
        env = self.env
        name, plan = decisions.candidate(env)
        self.assertEqual(name, "risk")
        self.assertEqual(
            [
                (g["parameter"], g["constant"], g["comparison"], g.get("unit"))
                for g in plan["guards"]
            ],
            [(0, 0, "lt", "MW"), (1, 0, "eq", None), (2, 5, "gt", "MWh")],
        )
        table = {
            tuple(row["arguments"]): (plan["codes"][row["result"]], len(row["path"]))
            for row in plan["cases"]
        }
        self.assertEqual(len(table), 48)
        for v in (-6, -5, 0, 5, 6, -(2**31)):
            self.assertEqual(table[-1, 1, v], ("RED", 1))
            self.assertEqual(table[0, 1, v], ("AMBER", 2))
            self.assertEqual(table[0, 0, v], ("AMBER" if abs(v) == 6 else "GREEN", 3))
        check = metrics.verify(env.report, env.catalog, env.inputs)
        unit = env.report["units"][self.ids[name]]
        for mutate in (
            lambda c: c["state_codes"].reverse(),
            lambda c: c["values"].clear(),
            lambda c: c["values"][0]["output"].update(unit="MW"),
            lambda c: c["values"][0]["reads"][0].update(path=[100000]),
            lambda c: c["values"].append(c["values"][0]),
            lambda c: c.update(report="1" * 64),
        ):
            bad = deepcopy(check)
            mutate(bad)
            self.assertIsNone(decision_cases.derive(env.report, unit, bad))
        for mutate in (
            lambda root: root["children"][0].update(op="le"),
            lambda root: root["children"][0]["children"][0].update(value=2),
            lambda root: root["children"][1]["children"][0].update(book="1" * 64),
            lambda root: root["children"][2]["children"][1]["children"][0]["children"][
                1
            ].update(value=4),
        ):
            r = deepcopy(env.report)
            mutate(r["returns"][plan["method"]]["root"])
            self.assertIsNone(
                decision_cases.derive(r, unit, dict(check, report=digest(r)))
            )

    def test_decision_receipt_requires_all_ordered_comparisons_and_arguments(self):
        env = self.env
        raw = next(row for row in self.records if row["entry"] == ENTRIES["risk"])
        proof = decisions.experiment(env)
        row = dict(raw, decision_experiment=proof)
        checks = metrics.verify(env.report, env.catalog, env.inputs)
        unit = env.report["units"][self.ids["risk"]]
        self.assertEqual(
            decision_cases.receipt(row, env.report, unit, checks)["revision"],
            digest(proof),
        )
        for mutate in (
            lambda p: p.update(executable=True),
            lambda p: p.update(production_verified=True),
            lambda p: p.update(observer="1" * 64),
            lambda p: p.update(entry=ENTRIES["heavy"]),
            lambda p: p["trials"].pop(),
            lambda p: p["trials"].reverse(),
            lambda p: p["trials"][0].update(result=True),
            lambda p: p["trials"][0]["path"][0].__setitem__(1, 1),
            lambda p: p["trials"][0]["arguments"].reverse(),
            lambda p: p["trials"][0].update(receipt=p["trials"][1]["receipt"]),
            lambda p: next(t for t in p["trials"] if len(t["path"]) == 3)[
                "path"
            ].reverse(),
        ):
            corrupt = deepcopy(proof)
            mutate(corrupt)
            self.assertIsNone(
                decision_cases.receipt(
                    dict(row, decision_experiment=corrupt), env.report, unit, checks
                )
            )
        self.assertIsNone(
            decision_cases.receipt(
                dict(row, source={"kind": "sqlite_snapshot"}), env.report, unit, checks
            )
        )
        # Expanded decision tables never become raw values in the model input.
        self.assertEqual(
            project(env, [row if r is raw else r for r in self.records]), self.summary
        )

    def test_ownership_and_boundary_conflicts_follow_verified_arguments(self):
        data = deepcopy(self.data)
        env = self.env
        argument_flow.attach(env.report, data, project_catalog(env.catalog))
        for candidate, title, expected in (
            ("heavy", "筛选潮流越限线路", "below_reference"),
            ("heavy", "筛选有功潮流超阈值的线路", "inclusive"),
            ("heavy", "筛选满足阈值条件的线路", None),
            ("margin", "计算断面限额差值", "unlinked"),
            ("margin", "运行限额与累加结果的差值", None),
            ("risk", "断面限额与电量平衡综合判定", "unlinked"),
            ("risk", "越限与差值组合判定", "below_reference"),
            ("risk", "电量与限额综合判定", None),
        ):
            bound = data["candidates"][self.ids[candidate]]["result_scope"]
            item = dict(
                title=title,
                decision="suggest",
                question="有哪些资料？",
                unknowns=["待核"],
            )
            self.assertEqual(name_scope.conflict(bound, item), expected, title)
            if expected:
                self.assertEqual(
                    name_scope.reviewed(bound, item)["decision"], "abstain"
                )
        source = data["candidates"][self.ids["risk"]]["result_scope"]
        for field, value, reason in [
            ("question", "将差值与越限标记组合，分级含义是否确定？", "below_reference"),
            ("unknowns", ["超限状态是否已核实"], "below_reference"),
            ("title", "断面运行限额差值", "unlinked"),
            ("question", "是否有依据将入选解释成越限？", None),
            ("question", "是否已核实线路筛选标记？", None),
        ]:
            item = dict(title="", decision="abstain", unknowns=[])
            item[field] = value
            self.assertEqual(name_scope.conflict(source, item), reason, field)
            prior = {k: v for k, v in source.items() if k != "scope_policy"}
            self.assertIsNone(name_scope.conflict(prior, item))
        old = semantic.contextual_data(env.report, "", True)
        metrics.attach(env.report, env.catalog, env.inputs, old)
        grounding.prepare(
            env.report,
            old,
            env.catalog,
            env.inputs,
            scope_policy=operation_scope.BOUNDARIES,
        )
        self.assertNotIn(
            "boundary", old["candidates"][self.ids["heavy"]]["result_scope"]
        )
        self.assertNotIn(
            "unlinked_scalar", old["candidates"][self.ids["margin"]]["result_scope"]
        )

    def test_threshold_claims_belong_to_the_correct_argument_even_when_abstaining(self):
        env, catalog = self.env, project_catalog(self.env.catalog)
        current = deepcopy(self.data)
        argument_flow.attach(env.report, current, catalog)
        risk = self.ids["risk"]
        bound = current["candidates"][risk]["result_scope"]
        self.assertEqual(
            [
                (g["parameter"], g["constant"], g.get("subjects"))
                for g in bound["comparisons"]
            ],
            [(0, 0, ["运行限额"]), (1, 0, None), (2, 5, ["电量"])],
        )
        old = semantic.contextual_data(env.report, "", True)
        metrics.attach(env.report, env.catalog, env.inputs, old)
        grounding.prepare(
            env.report,
            old,
            env.catalog,
            env.inputs,
            scope_policy=operation_scope.CLAIMS,
        )
        argument_flow.attach(env.report, old, catalog)
        prior = old["candidates"][risk]["result_scope"]
        self.assertNotIn("comparisons", prior)
        for msg, bad in (
            ("限额差值阈值5的业务口径未确认", True),
            ("参数２的绝对值阈值为５ MW", True),
            ("运行限额差值的阈值是 -5 MW", True),
            ("电量平衡差值阈值为 0", True),
            ("电量差值的阈值为5.00001", True),
            ("电量临界值5.00 MWh 的依据是什么？", False),
            ("限额差值阈值为0，电量差值阈值为5", False),
            ("参数 0 和参数 2 的量纲是什么？", False),
            ("限额差值业务含义未确认，阈值5的适用范围待核", False),
            ("差值阈值5的适用范围待核", False),
        ):
            for field in ("question", "unknowns", "title"):
                item = dict(title="", question="", unknowns=[], decision="abstain")
                item[field] = [msg] if field == "unknowns" else msg
                self.assertIsNone(name_scope.conflict(prior, item))
                self.assertEqual(
                    name_scope.conflict(bound, item),
                    "comparison_binding" if bad else None,
                    msg,
                )
                if bad:
                    clean = name_scope.reviewed(bound, dict(item, decision="suggest"))
                    self.assertEqual(clean["decision"], "abstain")
                    self.assertNotIn(msg, str(clean))
        # A partial field match, a different slot, or a missing verified result
        # cannot be replaced with guesses from a function name.
        for mutate in (
            lambda data: data[risk]["synthetic_value_checks"].clear(),
            lambda data: data[self.ids["balance"]]["entry_evidence"][
                "checked_fields"
            ].clear(),
            lambda data: data[self.ids["margin"]]["synthetic_value_checks"].clear(),
        ):
            partial = deepcopy(self.data)
            mutate(partial["candidates"])
            argument_flow.attach(env.report, partial, catalog)
            self.assertNotIn("comparisons", partial["candidates"][risk]["result_scope"])

    def test_scalar_and_presence_do_not_prove_a_join(self):
        env, catalog = self.env, project_catalog(self.env.catalog)
        current = deepcopy(self.data)
        argument_flow.attach(env.report, current, catalog)
        risk = self.ids["risk"]
        row = current["candidates"][risk]
        bound = row["result_scope"]
        self.assertEqual(
            bound["missing_links"],
            [
                dict(
                    marker=1,
                    scalar=2,
                    contributors=["线路"],
                    objects=["电量"],
                    fields=["发电量", "用电量", "输入量"],
                )
            ],
        )
        old = semantic.contextual_data(env.report, "", True)
        metrics.attach(env.report, env.catalog, env.inputs, old)
        grounding.prepare(
            env.report,
            old,
            env.catalog,
            env.inputs,
            scope_policy=operation_scope.COMPARISONS,
        )
        argument_flow.attach(env.report, old, catalog)
        prior = old["candidates"][risk]["result_scope"]
        self.assertNotIn("missing_links", prior)
        for text, reason in [
            ("线路电量与限额综合判定", "missing_link"),
            ("线路、电量与限额综合判定", None),
            ("线路筛选标记与电量差的综合判定", None),
            ("限额差值阈值5的含义", "comparison_binding"),
        ]:
            item = dict(title=text, decision="suggest", question="", unknowns=[])
            self.assertEqual(name_scope.conflict(bound, item), reason)
            self.assertEqual(
                name_scope.conflict(prior, item),
                None if reason == "missing_link" else reason,
            )
            if reason:
                clean = name_scope.reviewed(bound, item)
                self.assertEqual(clean["decision"], "abstain")
                self.assertNotIn(text, str(clean))

        checks = metrics.verify(env.report, env.catalog, env.inputs)
        m = thresholds.fields(checks)
        m.extend(
            dict(r, method=v["method"]) for v in checks["values"] for r in v["reads"]
        )
        hints = [dict(term=k, label=v["label"]) for k, v in catalog.items()]
        flow = row["argument_flow"]
        self.assertEqual(
            argument_evidence.missing_links(env.report, flow, hints, m),
            bound["missing_links"],
        )
        for change in (
            dict(key=0),
            dict(identity="line"),
            dict(path=[999999]),
            dict(term="line"),
        ):
            bad = deepcopy(m)
            datum = next(x for x in bad if x["method"] == ENTRIES["balance"])
            datum.update(change)
            self.assertEqual(
                argument_evidence.missing_links(env.report, flow, hints, bad), []
            )
        self.assertEqual(argument_evidence.missing_links(env.report, flow, [], m), [])
        self.assertEqual(
            argument_evidence.missing_links(env.report, flow, hints, []), []
        )

    def test_key_changes_and_scalar_perturbations(self):
        result = argument_links.experiment(self.env)
        self.assertEqual(result["paired_calls"], 16)
        self.assertEqual(result["distinct_decisions"], 4)
        self.assertEqual(result["scalar_changes"], 2)
        self.assertEqual(result["same_result"], 6)
        self.assertEqual(result["broken_keys"], ["guard", "null"])
        self.assertFalse(result["executable"])

    def test_argument_evidence_and_counterexamples(self):
        data = deepcopy(self.data)
        self.attach(data, self.summary)
        catalog = project_catalog(self.env.catalog)
        argument_flow.attach(self.env.report, data, catalog)
        parent = data["candidates"][self.ids["risk"]]
        flow = parent["argument_flow"]
        left, middle, right = flow["inputs"]
        self.assertEqual(
            [x["transform"] for x in (left, middle, right)],
            ["value", "nonempty", "value"],
        )
        self.assertEqual(
            [x["producers"][0]["candidate"] for x in flow["inputs"]],
            [self.ids[k] for k in ("margin", "heavy", "balance")],
        )
        self.assertEqual(
            left["producers"][0]["upstream"][0]["candidate"], self.ids["flow"]
        )
        self.assertEqual(
            {x["parameter"] for x in flow["single_changes"] if x["result_changed"]},
            {0, 1, 2},
        )
        self.assertEqual(len(flow["single_changes"]), 5)
        self.assertEqual(
            flow["same_arguments"], [{"cases": [0, 4], "result_changed": False}]
        )
        self.assertNotIn([0, 3], [x["cases"] for x in flow["single_changes"]])
        bound = parent["result_scope"]
        for question, reason in (
            ("是否依据越限线路数、电量差值判定？", "argument_count"),
            ("断面成员集合是否为空？", "argument_source"),
            ("线路数据是否有缺失？", None),
            ("线路集合是否为空？", None),
        ):
            item = dict(
                title="", decision="abstain", question=question, unknowns=["待核验"]
            )
            self.assertEqual(name_scope.conflict(bound, item), reason)
            if reason:
                self.assertNotEqual(
                    name_scope.reviewed(bound, item)["question"], question
                )
        for field in ("site", "candidate"):
            damaged = deepcopy(self.data)
            args = damaged["candidates"][self.ids["risk"]]["entry_evidence"][
                "state_arguments"
            ]
            args[1]["sources"][0][field] = args[0]["sources"][0][field]
            with self.assertRaises(ValueError):
                argument_flow.attach(self.env.report, damaged, catalog)
        changed = deepcopy(self.summary)
        changed["units"][self.ids["risk"]][0]["arguments"][0][-1] = 3
        with self.assertRaises(ValueError):
            self.attach(deepcopy(self.data), changed)
        legacy = deepcopy(self.summary)
        legacy["schema"] = runtime_evidence.LEGACY
        for trials in legacy["units"]:
            for case in trials:
                case.pop("steps")
                case["path_checked"] = bool(
                    case["arguments"]
                    or case["branches"]
                    or any(c[1] for c in case["callbacks"])
                )
        for case in legacy["units"][self.ids["risk"]]:
            for arg in case["arguments"]:
                arg.pop()
        without_values = deepcopy(self.data)
        self.attach(without_values, legacy)
        argument_flow.attach(self.env.report, without_values, catalog)
        self.assertFalse(
            without_values["candidates"][self.ids["risk"]]["argument_flow"][
                "single_changes"
            ]
        )

    def test_graph_uses_same_argument_bindings_and_rejects_corrupt_groups(self):
        env = self.env
        audit = offline_audit(env.report, env.catalog, env.inputs, grounded=True)
        db_path = self.base / "graph"
        case = next(row for row in self.records if row["entry"] == ENTRIES["risk"])
        save(
            env.report,
            db_path,
            case["namespace"],
            audit=audit,
            catalog=env.catalog,
            transfer=(
                (env.root / "states.json").read_bytes(),
                env.report["package_sha256"],
            ),
        )
        metrics.install(db_path, metrics.verify(env.report, env.catalog, env.inputs))
        store = Drafts(db_path)

        def view():
            return store.expressions(store.get(case["draft"]))["derived"]

        legacy = deepcopy(case)
        for row in legacy["cases"]:
            for arg in row["arguments"]:
                arg.pop("group")
        self.assertEqual(install(db_path, {7: env}, [legacy]), 1)
        self.assertNotIn("argument_contrasts", view()["observations"][0])
        for change in (
            {"group": False},
            {"group": 1},
            {"call": 26},
            {"parameter": 2},
            {"matched": False},
            {"method": "unrelated"},
        ):
            bad = deepcopy(case)
            bad["cases"][0]["arguments"][0].update(change)
            with self.assertRaises(ValueError):
                install(db_path, {7: env}, [bad])
        self.assertEqual(install(db_path, {7: env}, [case]), 1)
        self.assertEqual(install(db_path, {7: env}, [case]), 0)
        projection = view()
        self.assertEqual(
            projection["operator_review"]["reason"], "requires_other_units"
        )
        data = deepcopy(self.data)
        self.attach(data, self.summary)
        argument_flow.attach(env.report, data, project_catalog(env.catalog))
        flow = data["candidates"][self.ids["risk"]]["argument_flow"]
        self.assertEqual(projection["argument_flow"]["inputs"], flow["inputs"])
        limits = data["candidates"][self.ids["risk"]]["result_scope"]["input_limits"]
        self.assertEqual(projection["input_limits"], limits)
        self.assertEqual(
            projection["missing_links"],
            data["candidates"][self.ids["risk"]]["result_scope"]["missing_links"],
        )
        self.assertEqual(len(limits), 2)
        self.assertNotIn("operation_scope", projection)
        checks = projection["observations"][0]["argument_contrasts"]
        self.assertEqual(checks["single_changes"], flow["single_changes"])
        self.assertEqual(checks["same_arguments"], flow["same_arguments"])

    def test_inference_cli_replay_and_unchanged_authority(self):
        env = self.env
        out = self.base / "audit"
        argv = [
            "semantic",
            "--out",
            str(out),
            "--mask",
            "--runtime-sha",
            digest(self.summary),
        ]
        for key, value in (
            ("runtime", self.summary),
            ("report", env.report),
            ("catalog", env.catalog),
            *env.inputs.items(),
        ):
            path = self.base / ("input-" + key + ".json")
            path.write_bytes(encode(value))
            argv.extend(("--" + key, str(path)))
        with self.assertRaises(ValueError):
            runtime_evidence.load(self.base / "input-runtime.json", "0" * 64)
        requests = []

        def respond(model, request):
            requests.append(request)
            rows = abstain(request)["items"]
            return {
                "items": [{k: r[k] for k in grounding.MODEL_FIELDS} for r in rows]
            }, "offline-test"

        with (
            patch("sys.argv", argv),
            patch.object(semantic, "Settings") as settings,
            patch.object(semantic, "complete", respond),
            redirect_stdout(StringIO()),
        ):
            settings.return_value.models = {"dummy": {"profile_revision": "0" * 64}}
            settings.return_value.selection = {"llm": "dummy"}
            semantic.main()
        self.assertGreater(len(requests), 1)
        self.assertTrue(all("trial_legend" in req for req in requests))
        for req in requests:
            text = encode(req).decode()
            for token in (
                "goas/",
                "synthetic_result",
                "invalid_primary",
                "duplicate_id",
                "quality_skip",
                "sqlite_snapshot",
                "90,12,100",
                digest(self.summary),
                env.instrumentation,
            ):
                self.assertNotIn(token, text)
        seen = {c["id"]: c for req in requests for c in req["candidates"]}
        risk = seen[self.ids["risk"]]
        self.assertEqual(
            {
                r["id"]
                for r in risk["relations"]
                if r["direction"] == "calls" and r["direct"]
            },
            {self.ids[k] for k in ("heavy", "margin", "balance")},
        )
        self.assertEqual(
            {
                r["id"]
                for r in risk["relations"]
                if r["direction"] == "calls" and not r["direct"]
            },
            {self.ids["flow"]},
        )
        self.assertEqual(
            risk["argument_flow"]["inputs"][0]["producers"][0]["operation"], "subtract"
        )
        self.assertTrue(all(r["status"] == "abstain" for r in risk["relations"]))
        self.assertEqual(
            risk["synthetic_trials"][0]["arguments"],
            [[25, 0, 0], [25, 1, 0], [25, 2, 0]],
        )
        audit = json.loads((out / "audit.json").read_text())
        notes, details = semantic.annotations(env.report, audit, env.catalog)
        self.assertFalse(notes["notes"])
        base = offline_audit(
            env.report, env.catalog, env.inputs, grounded=True, bind_arguments=True
        )
        base["model"] = audit["model"]
        pair = compare(env.report, env.catalog, base, audit)
        self.assertEqual(pair["neither"], list(range(10)))
        combined = accumulate(env.report, env.catalog, base, audit)
        self.assertEqual(len(combined["candidates"]), 10)
        self.assertTrue(all(not x["hypothesis_audits"] for x in combined["candidates"]))
        self.assertEqual(
            combined["static"]["clauses"], combined["cumulative"]["clauses"]
        )
        self.assertEqual(combined["cumulative"]["samples"], 32)
        for altered in (dict(base, profile="a" * 64), dict(base, masked=False), audit):
            with self.assertRaises(ValueError):
                compare(env.report, env.catalog, altered, audit)
        self.assertTrue(all("合成试验" in d["basis"] for d in details.values()))
        for change in (
            "runtime_sha256",
            "runtime",
            "argument_policy",
            "both",
            "observer",
            "reads",
        ):
            bad = deepcopy(audit)
            if change == "both":
                del bad["runtime"], bad["runtime_sha256"]
            elif change in ("observer", "reads"):
                if change == "observer":
                    bad["runtime"]["observer"] = "a" * 64
                else:
                    bad["runtime"]["units"][0][0]["reads"][1][1] += 1
                bad["runtime_sha256"] = digest(bad["runtime"])
            else:
                bad.pop(change)
            with self.assertRaises(ValueError):
                semantic.annotations(env.report, bad, env.catalog)
        directory = self.base / "review"
        save(
            env.report,
            directory,
            "trial",
            audit=audit,
            catalog=env.catalog,
            transfer=(
                (self.base / "states.json").read_bytes(),
                env.report["package_sha256"],
            ),
        )
        store = Drafts(directory)
        for row in store.list():
            doc = store.get(row["id"])["document"]
            self.assertFalse(doc["logic_ir"]["rules"])
            self.assertIn("合成试验", doc["knowledge"]["guidance"])
            self.assertNotIn("仅有静态证据", doc["knowledge"]["guidance"])
