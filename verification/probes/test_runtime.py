"""Offline dynamic tests. Only the preselected, checked-in GOAS code can run."""

import asyncio
from contextlib import closing
from copy import copy, deepcopy
from hashlib import sha256
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from akg.knowledge import digest
from analyzer import metrics
from analyzer.distill import screen
from analyzer.store import save
from verification.goas.evaluation.lineage import offline_audit
from workbench import operator_index, selector_boundary, selector_template as template
from workbench.explore import GraphReader
from workbench.drafts import Drafts
from workbench.observations import (
    display_groups,
    reused,
    sampled_callers,
    earlier_comparison,
)
from workbench.graph import stored_graph
from .fixture import Fixture, ENTRIES, state_eval, tool
from . import (
    akg_line_selector,
    client,
    consumers,
    delivery,
    observe,
    operator_build,
    selection,
    reuse,
    variants,
)
from .install import install
from .test_sources import SyntheticServices
from .run import synthetic, masked_operator_cases, sample_receipt


class RuntimeTests(SyntheticServices, TestCase):
    @classmethod
    def setUpClass(cls):
        work = TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.root = Path(work.name)
        env = Fixture(cls.root)
        cls.layers = {v: env.for_version(v) for v in (7, 6, 5)}
        cls.cases = {item["entry"]: item for item in synthetic(cls.layers)}
        cls.archive = cls.root / "operator.pyz"
        cls.preview = operator_build.package(cls.layers[6], cls.archive)

    @classmethod
    def additional(cls):
        if not hasattr(cls, "reuse_proof"):
            tmp = TemporaryDirectory()
            cls.addClassCleanup(tmp.cleanup)
            other = cls.other = Path(tmp.name) / "extra-callers"
            cls.reuse_proof = asyncio.run(
                reuse.experiment(other, cls.layers[6], cls.archive, cls.preview)
            )
        return deepcopy(cls.reuse_proof)

    def test_reuse_is_scoped_to_fields_and_compared_with_a_different_caller(self):
        comparison = self.additional()
        self.assertEqual(comparison["selected"], 2)
        self.assertEqual(comparison["cases"], 24)
        self.assertEqual(
            comparison["differences"],
            dict(comparison=9, quantity=5, projection=4, distinct=1),
        )
        self.assertEqual(comparison["mcp"]["confirmed"], 26)
        self.assertEqual(comparison["mcp"]["rejected"], 7)
        self.assertFalse(comparison["executable"] or comparison["published"])

        loops = comparison["loops"]
        self.assertEqual(
            (loops["cases"], loops["typed"], len(loops["candidates"])), (48, 5, 2)
        )
        self.assertEqual(
            loops["differences"],
            {
                "comparison": 23,
                "quantity": 10,
                "projection": 7,
                "distinct": 2,
                "break": 2,
                "sort": 1,
            },
        )
        self.assertEqual(loops["mcp"]["confirmed"], 50)
        self.assertEqual(loops["mcp"]["archive"], comparison["mcp"]["archive"])

    def test_ordered_reuse_receipts_cannot_switch_tools_or_evidence(self):
        item = self.additional()

        def valid(reuse):
            op = dict(item["mcp"], operator=item["operator"], reuse=reuse)
            return reused(op, item["primary"])

        old = dict(item, schema="akg.synthetic-reuse/1")
        self.assertFalse(valid(old))
        del old["loops"]
        self.assertTrue(valid(old))
        for change in (
            lambda v: v.update(candidates=v["candidates"][:1] * 2),
            lambda v: v.update(report=item["second"]),
            lambda v: v.update(operator="f" * 64),
            lambda v: v.update(published=True),
            lambda v: v["differences"].update(sort=0),
            lambda v: v["mcp"].update(revision="b" * 64),
            lambda v: v["mcp"].update(confirmed=2),
        ):
            corrupted = deepcopy(item)
            change(corrupted["loops"])
            self.assertFalse(valid(corrupted))

    def test_screening_requires_complete_verified_fields(self):
        base = self.layers[6]
        for change in ("unit", "missing", "version", "ambiguous"):
            inputs = deepcopy(base.inputs)
            line = next(r for r in inputs["rows"]["sources"] if r["key"] == "lines")
            if change == "unit":
                line["columns"][1]["unit"] = "MW"
            if change == "missing":
                attrs = inputs["dictionary"]["attributes"]
                attrs[:] = [a for a in attrs if a["code"] != "GOAS.LINE_ID"]
            if change == "version":
                line["reader_sha256"] = "0" * 64
            if change == "ambiguous":
                inputs["rows"]["sources"].append(deepcopy(line))
            with self.subTest(change=change), self.assertRaises(ValueError):
                screen(base.report, base.catalog, inputs)

    def rows(self, name):
        return {c["case"]: c for c in self.cases[ENTRIES[name]]["cases"]}

    def test_versions_and_all_outcomes(self):
        self.assertEqual(set(self.cases), set(ENTRIES.values()))
        self.assertEqual(sum(len(v["cases"]) for v in self.cases.values()), 32)
        for item in self.cases.values():
            self.assertFalse(item["production_verified"] or item["executable"])
            for c in item["cases"]:
                self.assertEqual(c["status"], "match")
                self.assertIs(c["path_matches"], True)
                self.assertTrue(c["original_matches"] and c["observed_matches"])
        self.assertEqual(len({env.revision for env in self.layers.values()}), 3)
        for env in self.layers.values():
            self.assertEqual(env.classes, self.layers[7].classes)
        self.assertEqual(self.rows("heavy")["guard"]["outcome"], "guard")
        self.assertEqual(
            self.rows("heavy")["equal_negative"]["synthetic_result"], "[A]"
        )
        self.assertEqual(self.rows("heavy")["below"]["synthetic_result"], "[]")
        for row in self.rows("channels").values():
            self.assertGreaterEqual(len(row["comparisons"]), 4)
        self.assertEqual(
            [b["offset"] for b in self.rows("heavy")["guard"]["comparisons"]], [70]
        )
        self.assertEqual(
            [v["calls"] for v in self.rows("circuits")["empty"]["callbacks"]], [0, 0]
        )
        self.assertEqual(
            [
                (v["kind"], v["offset"])
                for v in self.rows("circuits")["empty"]["comparisons"]
            ],
            [("pipeline", 18), ("pipeline", 28)],
        )
        self.assertEqual(
            self.rows("flow")["baseline"]["comparisons"][0]["observed_count"], 2
        )
        self.assertEqual(
            self.rows("demand")["baseline"]["comparisons"][0]["observed_count"], 3
        )

    def test_readable_grouped_double_keeps_original_bits(self):
        item = deepcopy(self.cases[ENTRIES["demand"]])
        raw = item["cases"][0]["synthetic_result"]
        self.assertEqual(
            display_groups(item), {"baseline": "A = 1.75，B = 3.0", "zero": "A = 0.0"}
        )
        self.assertEqual(item["cases"][0]["synthetic_result"], raw)
        item["cases"][0]["synthetic_result"] = "A=7ff0000000000000"
        self.assertNotIn("baseline", display_groups(item))
        item["source"] = {"kind": "sqlite_snapshot"}
        self.assertEqual(display_groups(item), {})

    def test_equal_outputs_do_not_hide_swapped_groups_partial_sums_or_guard(self):
        for name, kind, source, before, after in [
            ("demand", "merge", "loads", "A,1000;A,2000", "A,2000;A,1000"),
            ("demand", "merge", "loads", "A,1000;B,1000", "B,1000;A,1000"),
            ("flow", "fold", "members", "L1,1;L2,-1", "L2,-1;L1,1"),
            ("heavy", "choice", "ratings", "", "L1,0"),
        ]:
            with self.subTest(method=name, source=before):
                env = self.layers[6 if name == "demand" else 7]
                payload = dict(state_eval.FIXTURE, **{source: before})
                swapped = dict(payload, **{source: after})
                rows, salt = env.invoke(name, payload)
                output, desired = observe.expected(env, name, payload, (), salt)
                other, wrong = observe.expected(env, name, swapped, (), salt)
                self.assertEqual(output, other)
                actual = observe.process(env, name, payload, (), rows, salt, desired)
                self.assertTrue(all(v["match"] for v in actual["comparisons"]))
                changed = observe.process(env, name, payload, (), rows, salt, wrong)
                self.assertTrue(
                    any(
                        t["kind"] == kind and not t["match"]
                        for t in changed["comparisons"]
                    )
                )
                if kind in ("merge", "fold"):
                    dropped = observe.process(env, name, payload, (), rows, salt, {})
                    self.assertTrue(
                        any(
                            t["kind"] == kind and not t["match"]
                            for t in dropped["comparisons"]
                        )
                    )

    def test_no_callbacks_with_empty_rows_still_requires_the_actual_stream_stages(self):
        env = self.layers[6]
        payload = {"lines": ""}
        args = (110,)
        rows, salt = env.invoke("circuits", payload, args)
        result, desired = observe.expected(env, "circuits", payload, args, salt)
        self.assertEqual(result, "")
        call = next(
            e
            for e in rows
            if e[0] == "call" and e[2].startswith("java/util/stream/Stream.filter:")
        )
        call[2] = next(
            e[2]
            for e in rows
            if e[0] == "call" and e[2].startswith("java/util/stream/Stream.map:")
        )
        changed = observe.process(env, "circuits", payload, args, rows, salt, desired)
        self.assertTrue(
            any(
                c["kind"] == "pipeline" and not c["match"]
                for c in changed["comparisons"]
            )
        )
        self.assertFalse(any(c["calls"] for c in changed["callbacks"]))

    def test_runtime_short_circuit_and_predicate_orientation(self):
        status = self.rows("status")
        for name, count in (("quality_skip", 0), ("invalid_value", 1), ("replace", 2)):
            calls = sum(
                c["count"]
                for c in status[name]["operations"]
                if c["operation"] == "parse_integer"
            )
            self.assertEqual(calls, count)
        self.assertEqual(status["invalid_value"]["outcome"], "number")
        self.assertEqual(status["quality_skip"]["synthetic_result"], "{G=UNKNOWN}")
        self.assertEqual(
            status["zero"]["synthetic_result"], status["replace"]["synthetic_result"]
        )
        balance = self.rows("balance")
        self.assertEqual(
            balance["baseline"]["synthetic_result"],
            balance["primary"]["synthetic_result"],
        )
        self.assertEqual(
            [r["key"] for r in balance["baseline"]["reads"]], ["energy", "backup"]
        )
        self.assertEqual([r["key"] for r in balance["primary"]["reads"]], ["energy"])
        risk = self.rows("risk")
        self.assertEqual(
            {c["synthetic_result"] for c in risk.values()}, {"RED", "AMBER", "GREEN"}
        )
        self.assertEqual(
            [a["matched"] for a in risk["baseline"]["arguments"]], [True] * 3
        )
        self.assertEqual(
            [r["path"] for r in risk["baseline"]["reads"] if r["key"] == "lines"],
            [[16, 13, 6, 36, 20], [17, 5, 36, 20]],
        )
        for name, jumps in (("baseline", 0), ("no_heavy", 1)):
            branch = next(
                b
                for b in risk[name]["branches"]
                if b["method"] == ENTRIES["risk"] and b["offset"] == 13
            )
            self.assertEqual(branch["jumped"], jumps)
            self.assertTrue(branch["verified"])

    def test_callback_arguments_and_proof_redaction(self):
        series = self.rows("circuits")
        self.assertEqual(
            [r["calls"] for r in series["duplicates"]["callbacks"]],
            [2 if c["role"] == "map" else 3 for c in series["duplicates"]["callbacks"]],
        )
        self.assertEqual(series["duplicates"]["result_rows"], 2)
        self.assertEqual(series["miss"]["result_rows"], 0)
        self.assertTrue(operator_build.collision(self.layers[6]))
        payload = {"lines": "private-a,110;private-b,220"}
        obs = observe.run(self.layers[6], "circuits", payload, (110,), synthetic=False)
        self.assertEqual(obs["result_rows"], 1)
        self.assertNotIn("private-", json.dumps(obs))
        self.assertNotIn("synthetic_result", obs)
        self.assertNotIn(
            "private-",
            json.dumps(
                masked_operator_cases(
                    operator_build.as_records(payload["lines"]), [110, 220]
                )
            ),
        )
        branch = next(b for b in obs["branches"] if b["opcode"] == "IF_ICMPNE")
        self.assertEqual(
            (branch["jumped"], branch["fell_through"], branch["verified"]), (1, 1, True)
        )

    def test_projection_checks_actual_values_without_disclosing_inputs(self):
        env = self.layers[6]
        payload = {"lines": "private-a,110;private-b,110;private-a,110"}
        expected = ["private-a", "private-b", "private-a"]
        for ids in (expected, expected[:2], sorted(expected), []):
            row = observe.run(
                env, "circuits", payload, (110,), synthetic=False, projection=ids
            )
            self.assertIs(row["projection_matches"], ids == expected)
            self.assertEqual(row["status"], "match" if ids == expected else "different")
            self.assertTrue(row["original_matches"] and row["path_matches"])
            self.assertEqual(row["result_rows"], 3)
            self.assertNotIn("private-", json.dumps(row))

    def test_selector_boundary_keeps_presentation_outside_the_operator(self):
        trial = asyncio.run(
            consumers.experiment(self.layers[6], self.archive, self.preview)
        )
        variants = trial["variants"]
        self.assertEqual(set(variants), {"comma", "colon", "semicolon"})
        self.assertEqual(len({v["projected"] for v in variants.values()}), 1)
        self.assertEqual(len({v["rendered"] for v in variants.values()}), 3)
        self.assertEqual(variants["colon"]["detected"], 3)
        self.assertEqual(variants["colon"]["rows"], [2, 2, 1, 3, 0, 2])
        self.assertEqual(trial["unsupported"]["reason"], "unresolved_return")
        unsupported = deepcopy(trial)
        unsupported["variants"]["comma"]["ids"] = ["private-row"]
        self.assertFalse(
            selector_boundary.accepted(
                self.cases[ENTRIES["circuits"]],
                {
                    **trial["mcp"],
                    "candidate": self.preview["proof"]["candidate"],
                    "operator": trial["operator"],
                    "boundary": unsupported,
                },
            )
        )
        case = self.cases[ENTRIES["circuits"]]
        op = dict(
            trial["mcp"],
            operator=trial["operator"],
            boundary=trial,
            candidate=self.preview["proof"]["candidate"],
        )
        self.assertTrue(selector_boundary.accepted(case, op))
        example = selector_boundary.example(op["name"], op["revision"])
        self.assertEqual(example["structuredContent"]["line_ids"], ["Z", "X", "Z"])
        self.assertEqual(
            selection.dispatch(**example["params"], revision=op["revision"]),
            example["structuredContent"],
        )
        self.assertFalse(example["structuredContent"]["production_authorized"])
        self.assertEqual(
            example["params"]["arguments"],
            dict(
                selector_boundary.public_cases()[3][0], expected_revision=op["revision"]
            ),
        )
        for key, wrong in (
            ("rows", [1] * 6),
            ("candidate", variants["colon"]["candidate"]),
            ("report", "f" * 64),
            ("rendered", "0" * 64),
            ("projected", "1" * 64),
        ):
            altered = deepcopy(op)
            altered["boundary"]["variants"]["comma"][key] = wrong
            with self.subTest(key=key):
                self.assertFalse(selector_boundary.accepted(case, altered))
        changed = deepcopy(op)
        changed["boundary"]["variants"]["colon"]["detected"] = 0
        self.assertFalse(selector_boundary.accepted(case, changed))
        self.assertFalse(
            selector_boundary.accepted(
                dict(case, source={"kind": "sqlite_snapshot"}), op
            )
        )

    def test_equal_counts_can_hide_treating_reference_codes_as_kv(self):
        raw = self.read("identity_codes").inputs
        converted = self.read("swapped_codes").inputs
        protocol = []
        for source in (raw, converted):
            protocol.extend(
                masked_operator_cases(
                    operator_build.as_records(source["lines"]), [110, 220]
                )
            )
        self.assertEqual(
            [ids for _, ids in protocol],
            [["R0", "R2"], ["R1", "R3"], ["R1", "R3"], ["R0", "R2"]],
        )
        for target, naive, expected in (
            (110, ["A", "C"], ["B", "D"]),
            (220, ["B", "D"], ["A", "C"]),
        ):
            for source, projected, status in (
                (raw, naive, "match"),
                (converted, expected, "match"),
                (converted, naive, "different"),
            ):
                event = observe.run(
                    self.layers[6],
                    "circuits",
                    source,
                    (target,),
                    synthetic=True,
                    projection=projected,
                )
                self.assertEqual(event["status"], status)
                self.assertEqual(event["result_rows"], 2)
                self.assertTrue(event["original_matches"] and event["path_matches"])
                self.assertEqual(event["projection_matches"], status == "match")
        # A bare integer is plausible in either execution. The tool has no
        # dictionary, so only the source projection can establish the unit.
        proof = asyncio.run(client.verify(self.archive, self.preview, protocol))
        self.assertEqual((proof["confirmed"], proof["rejected"]), (6, 7))
        self.assertFalse(proof["authorized"])

    def test_ordered_sample_uses_only_batch_tokens_and_integer_values(self):
        self.additional()
        protocol = masked_operator_cases(
            operator_build.as_records(
                "private-a,110;private-b,110;private-c,220;private-a,110"
            ),
            [110, 220, 330],
        )
        payload = variants.masked_payload(protocol)
        self.assertNotIn(b"private", payload)
        self.assertEqual(protocol[0][1], ["R0", "R1", "R0"])
        self.assertEqual(variants.verify_masked(self.other, protocol), [3, 1, 0])
        for mutation in (
            lambda p: p[0][0]["lines"][0].update(line_id="private-id"),
            lambda p: p[0][0]["lines"][0].update(extra=5),
            lambda p: p[0][0]["lines"][0].update(voltage_kv=True),
            lambda p: p[0][1].pop(),
            lambda p: p.pop(),
            lambda p: p[-1][0].update(voltage_kv=110),
        ):
            bad = deepcopy(protocol)
            mutation(bad)
            with self.assertRaises(ValueError):
                variants.masked_payload(bad)
        for wrong in (b"R1,R0,R0\tR0,R1,R0\n", b"R0,R1,R0\tR0,R0,R1\n"):
            with (
                patch.object(variants, "tool", return_value=wrong),
                self.assertRaisesRegex(ValueError, "masked caller differs"),
            ):
                variants.verify_masked(self.other, protocol)

    def test_cross_caller_summary_is_bound_to_the_current_sample(self):
        challenge = self.additional()
        origin = dict(
            kind="sqlite_snapshot",
            object="line",
            accepted=4,
            snapshot="a" * 64,
            environment="historical_copy",
            identity="b" * 64,
            backends={"example": "old"},
        )
        cases = [
            dict(
                case=label,
                result_rows=n,
                reads=[dict(rows=4)],
                path_matches=True,
                operator_matches=True,
                status="match",
                outcome="returned",
            )
            for label, n in (("hit_1", 3), ("hit_2", 1), ("absent", 0))
        ]
        op = dict(
            challenge["mcp"],
            reuse=challenge,
            confirmed=5,
            candidate=self.preview["proof"]["candidate"],
            operator=challenge["operator"],
        )
        item = dict(
            source=origin,
            cases=cases,
            report=challenge["primary"],
            operator=op,
            draft="masked",
        )
        op["sample_reuse"] = sample_receipt(item, [3, 1, 0])
        self.assertTrue(sampled_callers(item, op))
        for change in (
            lambda t: t.update(source="c" * 64),
            lambda t: t.update(cases="d" * 64),
            lambda t: t.update(entries=[1, 1, 3]),
            lambda t: t.update(counts=[1, 3, 0]),
            lambda t: t.update(ordered=False),
            lambda t: t.update(production_verified=True),
            lambda t: t.update(raw_ids=["private"]),
            lambda t: t["reports"].reverse(),
        ):
            bad = deepcopy(op)
            change(bad["sample_reuse"])
            self.assertFalse(sampled_callers(item, bad))
        old = deepcopy(item)
        old["source"].update(
            paired_contract="1" * 64,
            paired_references=["2" * 64],
            receipts=[dict(reference="3" * 64)],
        )
        item["source"]["backends"] = {"example": "new"}
        self.assertFalse(sampled_callers(item, op))
        separate = earlier_comparison(item, old)
        self.assertTrue(separate["backend_changed"])
        self.assertEqual(separate["revision"], digest(old))
        old["source"]["snapshot"] = "4" * 64
        self.assertIsNone(earlier_comparison(item, old))
        old["source"]["snapshot"] = item["source"]["snapshot"]
        old["operator"]["revision"] = "5" * 64
        self.assertIsNone(earlier_comparison(item, old))

    def test_exact_anchors_and_response_correlation(self):
        env = self.layers[7]
        payload = state_eval.FIXTURE
        events, salt = env.invoke("balance", payload)
        _, desired = observe.expected(env, "balance", payload, (), salt)
        for field, bad in [
            (1, "AclineDevMeasure"),
            (2, "backup"),
            (3, "0" * 64),
            (4, "0" * 64),
        ]:
            forged = deepcopy(events)
            next(r for r in forged if r[0] == "read")[field] = bad
            with self.assertRaises(ValueError):
                observe.process(env, "balance", payload, (), forged, salt, desired)
        for name in ("arbitrary", "goas/Analysis.status", "java.lang.System"):
            with self.assertRaises(ValueError):
                env.invoke(name, payload)
        fake = env.observed / "goas" / "Other.class"
        fake.write_bytes(b"not bytecode")
        try:
            with self.assertRaisesRegex(ValueError, "changed fixture"):
                env.invoke("status", payload)
        finally:
            fake.unlink()

    def test_template_rejects_same_quantity_and_type_with_different_field_roles(self):
        target = self.layers[6]
        for role, group in (("condition", "metrics"), ("projection", "attributes")):
            alternate = copy(target)
            alternate.inputs = deepcopy(target.inputs)
            column = next(
                e
                for e in alternate.inputs["dictionary"][group]
                if e["code"] == template.ROLES[role]["code"]
            )
            column["code"] = "TEST.OTHER"
            report = screen(target.report, target.catalog, alternate.inputs)
            (candidate,) = report["candidates"]
            self.assertEqual(candidate["definition"], template.DEFINITION)
            self.assertNotEqual(candidate["operator"], report["template"]["operator"])
            self.assertEqual(report["template"]["matches"], [])
            out = self.root / (role + ".pyz")
            with self.assertRaisesRegex(ValueError, "no unique bound"):
                operator_build.package(alternate, out)
            self.assertFalse(out.exists())

    def test_preview_startup_refuses_a_rehashed_role_substitution(self):
        # Only the data manifest changes. All Python sources are the fixed builds.
        with ZipFile(self.archive) as bundle:
            original = {k: bundle.read(k) for k in template.FILES}
        tool([sys.executable, "-I", str(self.archive)])
        for role in ("condition", "projection"):
            item = deepcopy(self.preview["proof"])
            item["roles"][role]["code"] = "TEST.OTHER"
            item["operator"] = digest([item["definition"], item["roles"]])
            item["revision"] = digest(item)
            path = self.root / (role + "-mismatch.pyz")
            with ZipFile(path, "x") as bundle:
                for name, body in original.items():
                    bundle.writestr(name, body)
                bundle.writestr("preview.json", json.dumps(item))
            with self.assertRaisesRegex(ValueError, "fixture tool failed"):
                tool([sys.executable, "-I", str(path)])

    def test_selection_only_and_independent_mcp_contract(self):
        candidates = []
        for version in (6, 7):
            env = self.layers[version]
            found = screen(env.report, env.catalog, env.inputs)
            self.assertEqual(len(found["unselected"]), 9)
            self.assertFalse(found["executable"])
            (only,) = found["candidates"]
            self.assertFalse(only["executable"] or only["published"])
            self.assertEqual(only["definition"], template.DEFINITION)
            self.assertEqual(only["roles"], template.ROLES)
            self.assertEqual(found["template"]["matches"], [only["revision"]])
            self.assertEqual(found["template"]["operator"], only["operator"])
            self.assertEqual(only["evidence"]["entry"], ENTRIES["circuits"])
            candidates.append(only)
        self.assertEqual(candidates[0]["operator"], candidates[1]["operator"])
        self.assertNotEqual(candidates[0]["revision"], candidates[1]["revision"])
        with ZipFile(self.archive) as archive:
            self.assertEqual(set(archive.namelist()), {*template.FILES, "preview.json"})
            self.assertNotIn(b"goas/", archive.read("preview.json"))
        checks = asyncio.run(client.verify(self.archive, self.preview))
        self.assertEqual((checks["confirmed"], checks["rejected"]), (2, 7))
        self.assertFalse(checks["authorized"])
        with self.assertRaisesRegex(ValueError, "archive"):
            asyncio.run(
                client.verify(self.archive, dict(self.preview, archive="0" * 64))
            )
        for bad in ("", None, "a;b", "a,b", "\n", " " * 3, 10, "x" * 129):
            with self.assertRaises(ValueError):
                selection.select([dict(line_id=bad, voltage_kv=1)], 1)
        for bad in (False, "110", 2**31, 1.0, None):
            with self.assertRaises(ValueError):
                selection.select([], bad)

    def test_typed_unicode_rows_do_not_inherit_the_synthetic_jvm_byte_cap(self):
        env = self.layers[6]
        protocol = []
        for limit in (31, 32):
            sample = self.read("full_width", limit=limit)
            expected = [uid for uid, code in sample.rows if code == 7]
            self.assertEqual(len(expected), 16)
            self.assertEqual(selection.select(sample.lines, 220), expected)
            protocol.append((dict(lines=sample.lines, voltage_kv=220), expected))
            payload = sample.inputs
            size = len(payload["lines"].encode())
            if limit == 32:
                self.assertGreater(size, 16384)
                with self.assertRaisesRegex(ValueError, "fixture input bounds"):
                    env.invoke("circuits", payload, (220,))
            else:
                self.assertLess(size, 16384)
                event = observe.run(
                    env,
                    "circuits",
                    payload,
                    (220,),
                    synthetic=True,
                    projection=expected,
                )
                self.assertEqual(event["status"], "match")
                self.assertTrue(event["projection_matches"])
        invocation = asyncio.run(client.verify(self.archive, self.preview, protocol))
        self.assertEqual(invocation["confirmed"], len(protocol) + 2)

    def test_direct_selector_is_the_same_function_and_preserves_caller_input(self):
        select = akg_line_selector.select_line_ids_by_voltage
        self.assertIs(select, selection.select)
        cases = selector_boundary.public_cases()
        for arguments, expected in cases:
            before = deepcopy(arguments)
            result = select(**arguments)
            self.assertEqual(result, expected)
            result.clear()
            self.assertEqual(arguments, before)
            self.assertEqual(select(**arguments), expected)
        for bad in (True, 110.0, 2**31, -(2**31) - 1):
            with self.subTest(invalid=bad), self.assertRaises(ValueError):
                select([dict(line_id="Z", voltage_kv=bad)], 110)
        with self.assertRaises(ValueError):
            select([dict(line_id="Z", voltage_type=110)], 110)

    def test_import_and_stdio_agree_on_boundaries_and_invalid_inputs(self):
        values = (110, 220, 2**31 - 1, -(2**31), 0, 110)
        names = ("北", "T", "Z", "L", "X:Y", "Z", "Z", "A" * 128)
        valid = []
        for size in (0, 1, 2, 3, 4, 12, 32, 128, 255, 256):
            rows = [
                dict(
                    line_id=names[(3 * i + size) % len(names)], voltage_kv=values[i % 6]
                )
                for i in range(size)
            ]
            for kv in (110, 220, -(2**31), 2**31 - 1, 0, 500):
                ids = [row["line_id"] for row in rows if row["voltage_kv"] == kv]
                valid.append((dict(lines=rows, voltage_kv=kv), ids))
        invalid = [
            dict(lines=[], voltage_kv=v)
            for v in (False, True, 2**31, -(2**31) - 1, 110.0, "110", None)
        ]
        invalid.extend(
            dict(lines=[dict(line_id=k, voltage_kv=220)], voltage_kv=110)
            for k in ("", "  ", "x" * 129, "X,Y", "X;Y", "A\nB")
        )
        invalid.extend(
            [
                dict(lines=[dict(line_id="A", voltage_type=110)], voltage_kv=110),
                dict(lines=[dict(line_id="A", voltage_kv=110)] * 257, voltage_kv=110),
            ]
        )

        async def compare():
            async with client.connect(self.archive, self.preview["archive"]) as (
                session,
                revision,
            ):
                for args, expected in valid:
                    self.assertEqual(
                        akg_line_selector.select_line_ids_by_voltage(**args), expected
                    )
                    reply = await session.call_tool(
                        template.NAME, dict(args, expected_revision=revision)
                    )
                    self.assertFalse(reply.isError)
                    self.assertEqual(
                        reply.structuredContent,
                        dict(
                            line_ids=expected,
                            count=len(expected),
                            revision=revision,
                            production_authorized=False,
                        ),
                    )
                for args in invalid:
                    with self.assertRaises(ValueError):
                        akg_line_selector.select_line_ids_by_voltage(**args)
                    reply = await session.call_tool(
                        template.NAME, dict(args, expected_revision=revision)
                    )
                    self.assertTrue(reply.isError)

        asyncio.run(compare())

    def test_delivery_contains_only_the_selector_preview_and_checked_public_example(
        self,
    ):
        path = self.root / "operator-preview.zip"
        receipt = asyncio.run(delivery.build(self.archive, self.preview, path))
        self.assertEqual(receipt["sha256"], sha256(path.read_bytes()).hexdigest())
        self.assertFalse(receipt["production_authorized"] or receipt["published"])
        with ZipFile(path) as archive:
            expected = {
                "README.md",
                "example.json",
                "line-selector.pyz",
                "tool.json",
                "akg_line_selector.py",
            }
            source = archive.read("akg_line_selector.py")
            self.assertEqual(receipt["module"], sha256(source).hexdigest())
            with ZipFile(self.archive) as server:
                self.assertEqual(source, server.read("akg_line_selector.py"))
            self.assertEqual(
                receipt["module"], self.preview["proof"]["code"]["akg_line_selector.py"]
            )
            # Import only this fixture build, outside the checkout with no site packages.
            with TemporaryDirectory() as tmp:
                dst = Path(tmp) / "akg_line_selector.py"
                dst.write_bytes(source)
                code = """
import sys, json
sys.path.insert(0, sys.argv[1])
from akg_line_selector import select_line_ids_by_voltage
demo = json.load(sys.stdin)
request = demo["params"]["arguments"]
assert select_line_ids_by_voltage(request["lines"], request["voltage_kv"]) == demo["structuredContent"]["line_ids"]
assert not any(name in sys.modules for name in ("akg", "mcp", "workbench", "verification"))
"""
                tool(
                    [sys.executable, "-I", "-S", "-c", code, tmp],
                    archive.read("example.json"),
                )
                direct = tool(
                    [
                        sys.executable,
                        "-I",
                        "-S",
                        "-c",
                        "import sys,json; sys.path.insert(0, sys.argv[1])\n"
                        + selector_boundary.python_example()
                        + "\nprint(json.dumps([lines, ids]))",
                        tmp,
                    ]
                )
                rows, ids = json.loads(direct)
                demo = json.loads(archive.read("example.json"))
                self.assertEqual(rows, demo["params"]["arguments"]["lines"])
                self.assertEqual(ids, demo["structuredContent"]["line_ids"])
            self.assertEqual(
                sorted(archive.namelist()), sorted(expected | {"SHA256SUMS"})
            )
            self.assertEqual(
                archive.read("line-selector.pyz"), self.archive.read_bytes()
            )
            self.assertEqual(
                json.loads(archive.read("tool.json")), self.preview["contract"]
            )
            self.assertEqual(
                json.loads(archive.read("example.json")),
                selector_boundary.example(selection.NAME, self.preview["revision"]),
            )
            self.assertEqual(
                archive.read("SHA256SUMS").decode().splitlines(),
                [
                    f"{sha256(archive.read(n)).hexdigest()}  {n}"
                    for n in sorted(expected)
                ],
            )
        for key in ("revision", "archive", "contract", "authorized", "module"):
            wrong = deepcopy(self.preview)
            if key == "module":
                wrong["proof"]["code"]["akg_line_selector.py"] = "0" * 64
            elif key == "authorized":
                wrong["proof"]["authorized"] = True
            else:
                wrong[key] = "0" * 64
            missing = self.root / "bad-delivery.zip"
            with (
                self.subTest(key=key),
                self.assertRaisesRegex(ValueError, "changed preview"),
            ):
                asyncio.run(delivery.build(self.archive, wrong, missing))
            self.assertFalse(missing.exists())

    def test_evidence_is_bound_to_import_and_never_authorizes(self):
        env = self.layers[6]
        audit = offline_audit(env.report, env.catalog, env.inputs, grounded=True)
        case = deepcopy(self.cases[ENTRIES["circuits"]])
        station = self.cases[ENTRIES["stations"]]
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            save(
                env.report,
                directory,
                case["namespace"],
                audit=audit,
                catalog=env.catalog,
                entries=[case["entry"], station["entry"]],
                transfer=(
                    (env.root / "functions.json").read_bytes(),
                    env.report["package_sha256"],
                ),
            )
            d = Drafts(directory)
            initial = d.list()
            metrics.install(
                directory, metrics.verify(env.report, env.catalog, env.inputs)
            )
            altered = deepcopy(case)
            altered["cases"][0]["reads"][0]["path"].pop(0)
            with self.assertRaises(ValueError):
                install(directory, self.layers, [station, altered])
            with self.assertRaises(ValueError):
                install(
                    directory,
                    self.layers,
                    [dict(station, backend_check_sha256="a" * 64)],
                )
            self.assertNotIn(
                "observations", d.expressions(d.get(station["draft"]))["derived"]
            )
            challenge = self.additional()
            metadata = self.preview["proof"]
            valid = dict(
                case,
                operator=dict(
                    candidate=metadata["candidate"],
                    operator=metadata["operator"],
                    validation=metadata["validation"],
                    code=metadata["code"],
                    reuse=challenge,
                    **challenge["mcp"],
                ),
            )
            for change in (
                "candidate",
                "operator",
                "revision",
                "archive",
                "reuse",
                "code",
                "witness",
                "missing_template",
            ):
                altered = deepcopy(valid)
                op = altered["operator"]
                if change == "reuse":
                    op["reuse"]["differences"]["quantity"] = 0
                elif change == "code":
                    op["code"]["selection.py"] = "0" * 64
                elif change == "missing_template":
                    op["code"].pop("selector_template.py")
                elif change == "witness":
                    op["validation"]["witness"] = "0" * 64
                else:
                    op[change] = "0" * 64
                with self.subTest(change=change), self.assertRaises(ValueError):
                    install(directory, self.layers, [altered])
            self.assertEqual(install(directory, self.layers, [valid]), 1)
            # The index only sees revision-checked graph evidence. A later,
            # valid observation without a preview must retire its older links.
            reader = GraphReader(d)
            summary = reader.read({"mode": "operators"})
            self.assertEqual(
                (summary["operators"], summary["revisions"], summary["reviewed_units"]),
                (1, 1, 1),
            )
            self.assertFalse(summary["executable"] or summary["published"])
            (card,) = summary["releases"]["items"]
            (link,) = card["origins"]["items"]
            self.assertEqual(link["draft"], case["draft"])
            self.assertEqual(card["revision"], self.preview["revision"])
            self.assertEqual(card["roles"], template.ROLES)
            self.assertNotIn("cases", card)
            self.assertNotIn("example", card)
            self.assertNotIn("python_example", card)
            self.assertEqual(card["module_sha256"], metadata["code"][template.MODULE])
            self.assertNotIn("synthetic_result", json.dumps(summary))
            for scope in ("knowledge", "fixture"):
                self.assertEqual(
                    reader.read({"mode": "operators", "scope": scope})["operators"], 0
                )
            with closing(d.connect()) as db:
                graph = stored_graph(db)
            source = next(n for n in graph["nodes"] if n.get("draft") == case["draft"])
            record = source["derived"]["observations"][0]

            def releases(records):
                test = deepcopy(source)
                test["derived"]["observations"] = records
                return operator_index.collect([test])

            with_demo = deepcopy(record)
            with_demo["projection_examples"] = selector_boundary.examples()
            (current,) = releases([with_demo])["groups"]
            self.assertEqual(
                current["python_example"], selector_boundary.python_example()
            )
            earlier = deepcopy(with_demo)
            del earlier["operator"]["code"][template.MODULE]
            earlier["operator"]["revision"] = "c" * 64
            (old,) = releases([earlier])["groups"]
            self.assertIn("example", old)
            self.assertNotIn("module_sha256", old)
            self.assertNotIn("python_example", old)
            earlier["operator"]["revision"] = record["operator"]["revision"]
            self.assertEqual(releases([earlier, record])["conflicts"], 1)
            paired = deepcopy(record)
            paired["source"] = {"kind": "sqlite_snapshot"}
            combined = releases([record, paired])
            self.assertEqual((combined["operators"], combined["revisions"]), (1, 1))
            self.assertEqual(len(combined["groups"][0]["origins"][0]["receipts"]), 2)
            failed = deepcopy(paired)
            failed["cases"][0]["status"] = "different"
            blocked = releases([record, failed])
            self.assertEqual((blocked["differences"], blocked["operators"]), (1, 0))
            self.assertEqual(blocked["deferred"][0]["reason"], "trial_difference")
            changed = deepcopy(paired)
            changed["operator"]["archive"] = "a" * 64
            clash = releases([record, changed])
            self.assertEqual((clash["conflicts"], clash["operators"]), (1, 0))
            changed["operator"]["revision"] = "b" * 64
            split = releases([record, changed])
            self.assertEqual((split["operators"], split["revisions"]), (1, 2))
            for bad in (
                dict(production_verified=True),
                dict(report="c" * 64),
                dict(draft="0" * 32),
            ):
                self.assertEqual(releases([dict(record, **bad)])["operators"], 0)
            verified = d.expressions(d.get(case["draft"]))["derived"]
            self.assertEqual(
                verified["operator_review"]["candidate"], metadata["candidate"]
            )
            self.assertEqual(
                verified["observations"][0]["operator"]["reuse"], challenge
            )
            self.assertEqual(install(directory, self.layers, [case]), 1)
            self.assertEqual(install(directory, self.layers, [case]), 0)
            retired = reader.read({"mode": "operators"})
            self.assertEqual(retired["operators"], 0)
            self.assertEqual(
                retired["deferred"]["items"][0]["reason"], "missing_receipt"
            )
            self.assertEqual(d.list(), initial)
            key = case["draft"]

            def view():
                return d.expressions(d.get(key))

            with closing(d.connect()) as db:
                nodes = stored_graph(db)["nodes"]
                hits = [
                    n["draft"]
                    for n in nodes
                    if n.get("derived", {}).get("observations")
                ]
                self.assertEqual(hits, [key])
            (receipt,) = view()["derived"]["observations"]
            self.assertEqual(receipt["revision"], digest(case))
            claims = view()["review"]["checks"]
            self.assertFalse(claims["executable"] or claims["complete"])
            self.assertEqual(
                sum(
                    r["layer"] == "production" and r["status"] == "unknown"
                    for r in claims["records"]
                ),
                6,
            )
            doc = d.get(key)
            doc["document"]["knowledge"]["evidence"] = [
                r
                for r in doc["document"]["knowledge"]["evidence"]
                if r["project"] != "AKG-Catalog"
            ]
            self.assertNotIn("observations", d.expressions(doc)["derived"])
            for change in (
                dict(observed="0" * 64),
                dict(check="1" * 64),
                dict(executable=True),
                dict(production_verified=True),
                dict(entry=station["entry"]),
            ):
                with self.assertRaises(ValueError):
                    install(directory, self.layers, [dict(case, **change)])
            later = dict(case, observer="c" * 64)
            self.assertEqual(install(directory, self.layers, [later]), 1)
            self.assertEqual(view()["derived"]["observations"][0]["observer"], "c" * 64)
            with closing(d.connect()) as db, db:
                db.execute(
                    "UPDATE runtime_observations SET payload='{}' WHERE revision=?",
                    (digest(later),),
                )
            self.assertNotIn("observations", view()["derived"])
            doc = d.get(key)
            doc["document"]["logic_ir"]["tools"][0]["revision"] = "x"
            self.assertIsNone(d.expressions(doc))
