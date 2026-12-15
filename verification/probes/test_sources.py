"""Synthetic protocol responses only. Never open a live source during tests."""

import asyncio
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import PropertyMock, patch
from zipfile import ZipFile

from akg.knowledge import digest
from workbench.observations import backend_checked
from . import embedded, local, release
from .backend import configuration


class SyntheticServices:
    """Protocol double for both read-contract tests and the fixed JVM exercise."""

    def read(self, change="", entry="circuits", limit=12, *, with_catalog=False):
        self.executed = []
        self.scope = []
        cases = {
            "line": [("opaque-1", 7), ("opaque-2", 8), ("opaque-3", 7)],
            "common_station": [("opaque-1", "假站"), ("opaque-2", "x,y")],
            "lookup": [(7, "220 kV"), (8, "500千伏")],
        }
        if change in ("identity_codes", "swapped_codes", "alias_codes"):
            cases["line"] = [("A", 110), ("B", 220), ("C", 110), ("D", 220)]
            labels = {
                "identity_codes": (110, 220),
                "swapped_codes": (220, 110),
                "alias_codes": (220, 220),
            }[change]
            cases["lookup"] = [(110, f"{labels[0]} kV"), (220, f"{labels[1]}千伏")]
        if change in ("alternating_view", "identical_view"):
            cases["line"] = [(f"opaque-{i}", 7 + i // 2) for i in range(4)]
            if change == "identical_view":
                cases["lookup"] = [(7, "7 kV"), (8, "8 kV")]
        if change == "unknown":
            cases["lookup"][1] = (8, "110/500kV")
        if change == "duplicate":
            cases["lookup"][1] = (7, "220kV")
        if change == "unqualified":
            cases["lookup"] = [(7, "220"), (8, "500")]
        if change == "id_boundary":
            cases["line"] = [("X:Y", 7), ("Z" * 128, 8), ("Z" * 129, 8)]
            cases["common_station"][1] = ("X:Y", "假站")
        if change == "wide_ids":
            cases["line"] = [
                ("甲" * 81, 7),
                ("乙" * 128, 8),
                ("丙" * 129, 7),
                ("𠮷" * 128, 7),
            ]
        if change == "full_width":
            cases["line"] = [(chr(0x20000 + i) * 128, 7 + i % 2) for i in range(limit)]
        if change == "repeat_id":
            cases["line"][1] = cases["line"][0]
        pending = {}

        async def reply(tool, args):
            self.scope.append(tool)
            if not tool.endswith("__describe_service"):
                self.assertEqual(
                    args.get("expected_data_environment"), "historical_copy"
                )
            provider = tool.split("__")[0]
            where = dict(
                source_instance="local-business-copy",
                data_environment="historical_copy",
                driver="sqlite",
                service_instance=provider,
            )
            values = dict(source_revision="sqlite-v1:" + "4" * 64)
            if tool.endswith("__describe_service"):
                values.update(
                    source_instance=where["source_instance"],
                    read_only_api=True,
                    data_environment="historical_copy"
                    if change != "environment"
                    else "unknown",
                    environment_basis="service_configuration",
                    raw_sql=False,
                    service_instance=provider,
                )
                if change == "wrong_backend":
                    where["driver"] = "dameng"
            elif tool == local.DISCOVER:
                values["object_types"] = [
                    dict(
                        object_type=k,
                        label="合成表",
                        queryable=True,
                        exploration=dict(table=k),
                    )
                    for k in cases
                ]
            elif tool in (local.TABLE, local.DESCRIBE):
                ref = args["table"]
                key = "CODE" if ref == "lookup" else "ID"
                fields = [key, "VOLTAGE_TYPE" if ref == "line" else "NAME"]
                columns = [dict(name=k, data_type="VARCHAR") for k in fields]
                if tool == local.DESCRIBE:
                    values.update(
                        physical_schema_verified=True,
                        metadata_complete=change != "partial",
                    )
                    values["registered_business_objects"] = [dict(object_type=ref)]
                    for col in columns:
                        col.update(
                            business_definitions=[{"PROPERTY_NAME_CHN": col["name"]}],
                            semantic_status="declared",
                            declared_links=[],
                            gateway_relations=[],
                        )
                    columns[1]["declared_links"] = [
                        dict(
                            target_table="lookup",
                            target_key="CODE",
                            target_label="NAME",
                            target_readable=True,
                            target_key_exists=True,
                            target_label_exists=change != "unreadable",
                        )
                    ]
                if change == "changed_type" and tool == local.TABLE:
                    columns[0]["data_type"] = "INTEGER"
                values.update(
                    table_ref=ref, primary_key=[key], readable=True, columns=columns
                )
            elif tool in (local.PREPARE, local.EXECUTE):
                request = args["request"]
                ref = request["table"]
                if ref == "lookup":
                    self.assertEqual(
                        request["filters"],
                        [
                            dict(
                                field="t.CODE",
                                op="in",
                                value=sorted({code for _, code in cases["line"]}),
                            )
                        ],
                    )
                query = digest(request)
                values.update(
                    query_ref=query,
                    query_executed=tool == local.EXECUTE,
                    execution_allowed=change != "denied",
                )
                if tool == local.PREPARE:
                    pending[ref] = query
                else:
                    self.assertEqual(query, pending.pop(ref))
                    self.assertEqual(query, args["expected_query_ref"])
                    self.executed.append(ref)
                    rows = [
                        dict(zip(request["columns"], r, strict=True))
                        for r in cases[ref]
                    ]
                    partial = ref != "lookup" or change == "truncated"
                    values.update(
                        rows=rows,
                        truncated=partial,
                        whole_result_returned=not partial,
                        returned_rows=len(rows),
                    )
                    if change == "environment_drift":
                        where["data_environment"] = "live_production"
                    if change == "version":
                        values["source_revision"] = "sqlite-v1:" + "5" * 64
                    if change == "changed_ref":
                        values["query_ref"] = "another"
                    if change == "other_service":
                        where["service_instance"] = "wrong"
            else:
                self.fail(tool)
            return dict(status="ok", data=values, provenance=where)

        return asyncio.run(
            local.collect(
                reply, entry, limit, "1" * 64, "in_process", with_catalog=with_catalog
            )
        )


class HistoricalTests(SyntheticServices, TestCase):
    def test_voltage_dictionary_is_part_of_the_projection(self):
        identity = self.read("identity_codes")
        swapped = self.read("swapped_codes")
        aliases = self.read("alias_codes")
        self.assertEqual(identity.voltages, swapped.voltages)
        self.assertEqual(aliases.voltages, (220,))
        self.assertEqual(aliases.inputs["lines"], "A,220;B,220;C,220;D,220")
        self.assertEqual(identity.inputs["lines"], "A,110;B,220;C,110;D,220")
        self.assertEqual(swapped.inputs["lines"], "A,220;B,110;C,220;D,110")
        # Counts, references and the main read agree while the dictionary changes.
        self.assertEqual(identity.evidence, swapped.evidence)
        self.assertEqual(identity.batches[0], swapped.batches[0])
        self.assertNotEqual(identity.batches[1], swapped.batches[1])
        swapped.evidence["access"] = "gateway_mcp"
        with self.assertRaisesRegex(
            ValueError, "different backend and gateway samples"
        ):
            local.pair(identity, swapped)

    def test_direct_operator_compares_code_membership_without_java_or_transport(self):
        for change, counts in (
            ("", [2, 1, 0]),
            ("identity_codes", [2, 2, 0]),
            ("swapped_codes", [2, 2, 0]),
            ("alias_codes", [4, 0]),
            ("unknown", [2, 0]),
        ):
            sample = self.read(change)
            with (
                self.subTest(change=change),
                patch.object(
                    local.Sample,
                    "inputs",
                    new_callable=PropertyMock,
                    side_effect=AssertionError("Java wire format used"),
                ),
            ):
                report = embedded.verify(sample)
                self.assertEqual(report["matched_rows"], counts)
                self.assertEqual(report["skipped"], sample.evidence["skipped"])
                self.assertEqual(report["all_sample_rows_checked"], change != "unknown")
                self.assertNotIn("opaque-", json.dumps(report))
                self.assertNotIn("query_ref", json.dumps(report))
                self.assertNotIn("voltage_kv", json.dumps(report))
                self.assertNotIn("line_id", report)
                self.assertFalse(report["production_authorized"])
                self.assertFalse(report["application_verified"])
        with self.assertRaises(ValueError):
            embedded.verify(self.read(entry="stations"))

    def test_direct_operator_rejects_same_count_wrong_ids_and_wrong_source(self):
        sample = self.read("swapped_codes")
        for wrong in (["A", "C"], ["D", "B"]):
            with patch.object(
                embedded, "select_line_ids_by_voltage", return_value=wrong
            ):
                with self.assertRaisesRegex(ValueError, "ordered selection"):
                    embedded.verify(sample)
        for key, value in (
            ("access", "gateway_mcp"),
            ("environment", "live_production"),
        ):
            altered = deepcopy(sample)
            altered.evidence[key] = value
            with self.assertRaises(ValueError):
                embedded.verify(altered)

    def test_direct_receipt_needs_the_same_backend_module_and_masked_result(self):
        sample = self.read()
        summary = embedded.verify(sample)
        module = summary["module_sha256"]
        op = dict(
            code={"akg_line_selector.py": module},
            backend_check=summary,
            sample_reuse=dict(counts=[2, 1, 0]),
        )
        self.assertTrue(backend_checked(sample.evidence, op))
        for field, bad in (
            ("source", "1" * 64),
            ("module_sha256", "2" * 64),
            ("matched_rows", [1, 2, 0]),
            ("matched_rows", [2, True, 0]),
            ("matched_rows", [2, 1, 1]),
            ("ordered_match", False),
            ("application_verified", True),
            ("production_authorized", True),
            ("raw", ["private"]),
        ):
            other = dict(op, backend_check={**summary, field: bad})
            with self.subTest(field=field):
                self.assertFalse(backend_checked(sample.evidence, other))
        self.assertFalse(backend_checked(sample.evidence, dict(op, code={})))
        self.assertFalse(backend_checked(dict(sample.evidence, snapshot="5" * 64), op))
        # Only four positive groups go to the JVM. The function itself checks all.
        larger = deepcopy(sample)
        larger.rows = tuple((str(i), i) for i in range(6))
        larger.kv_by_code = {i: i + 1 for i in range(6)}
        larger.evidence["accepted"] = 6
        larger.evidence["receipts"][0]["rows"] = 6
        proof = embedded.verify(larger)
        self.assertEqual(proof["matched_rows"], [1] * 6 + [0])
        op.update(backend_check=proof, sample_reuse=dict(counts=[1] * 4 + [0]))
        self.assertTrue(backend_checked(larger.evidence, op))
        proof["matched_rows"].pop(-2)
        self.assertFalse(backend_checked(larger.evidence, op))

    def test_local_cli_only_reads_the_requested_sample_and_redacts_failures(self):
        sample = self.read()
        with (
            patch.object(embedded.logging, "disable"),
            patch.object(embedded, "direct", return_value=sample) as read,
            patch.object(embedded, "profile_path", return_value="local"),
            patch.object(local, "local_session", side_effect=AssertionError("gateway")),
            patch("subprocess.Popen", side_effect=AssertionError("external process")),
            redirect_stderr(StringIO()) as err,
            redirect_stdout(StringIO()) as out,
        ):
            self.assertEqual(embedded.main(["--limit", "12"]), 0)
            read.assert_awaited_once_with("circuits", 12, "local")
            self.assertEqual(json.loads(out.getvalue()), embedded.verify(sample))
            read.side_effect = RuntimeError("private value")
            self.assertEqual(embedded.main(["--limit", "12"]), 2)
            self.assertNotIn("private", err.getvalue())
            self.assertIn("RuntimeError", err.getvalue())
            with self.assertRaises(SystemExit):
                embedded.main(["--limit", "33"])
            self.assertEqual(read.await_count, 2)

    def test_expected_check_binds_the_whole_summary_and_fails_closed(self):
        sample = self.read()
        summary = embedded.verify(sample)
        reference = digest(summary)
        for expected in ("", "bad", reference.upper(), "x" * 64):
            with (
                patch.object(embedded.logging, "disable"),
                patch.object(embedded, "direct") as read,
                redirect_stderr(StringIO()) as err,
                redirect_stdout(StringIO()) as out,
            ):
                self.assertEqual(embedded.main(["--expected-check", expected]), 2)
                self.assertIn("invalid direct check digest", err.getvalue())
                self.assertFalse(out.getvalue())
                read.assert_not_called()
        with (
            patch.object(embedded.logging, "disable"),
            patch.object(embedded, "direct", return_value=sample),
            redirect_stderr(StringIO()) as err,
            redirect_stdout(StringIO()) as out,
        ):
            self.assertEqual(embedded.main(["--expected-check", reference]), 0)
            self.assertEqual(json.loads(out.getvalue()), summary)
            sample.evidence["wheels"] = {"epri-query-mcp": "0" * 64}
            self.assertEqual(
                embedded.verify(sample)["matched_rows"], summary["matched_rows"]
            )
            self.assertEqual(embedded.main(["--expected-check", reference]), 2)
            self.assertEqual(json.loads(out.getvalue()), summary)
            self.assertIn("direct check differs", err.getvalue())
            self.assertNotIn("opaque-", err.getvalue())

    def test_catalog_lookup_and_redaction(self):
        value = self.read()
        self.assertEqual(
            value.inputs, {"lines": "opaque-1,220;opaque-2,500;opaque-3,220"}
        )
        self.assertEqual(value.voltages, (220, 500))
        self.assertEqual(self.executed, ["line", "lookup"])
        self.assertNotIn("opaque-", json.dumps(value.evidence))
        self.assertNotIn("opaque-", repr(value))
        subset = self.read("unknown")
        self.assertEqual(subset.evidence["skipped"]["unresolved_voltage"], 1)
        self.assertEqual(subset.voltages, (220,))
        stations = self.read(entry="stations")
        self.assertEqual(stations.inputs, {"stations": "opaque-1,假站"})
        self.assertEqual(stations.evidence["skipped"]["unrepresentable"], 1)
        self.assertEqual(self.executed, ["common_station"])
        for label in (
            7,
            None,
            "500",
            "500V",
            "220.0kV",
            "500-750 kV",
            "±110kV",
            "500kV/220kV",
            "1e4kV",
        ):
            self.assertIsNone(local.integer_kv(label))

    def test_historical_line_ids_match_the_selector_and_transport_boundaries(self):
        line = self.read("id_boundary")
        self.assertEqual(line.inputs["lines"], "X:Y,220;" + "Z" * 128 + ",500")
        self.assertEqual(line.evidence["skipped"]["unrepresentable"], 1)
        self.assertEqual(line.evidence["accepted"], 2)
        self.assertNotIn("X:Y", json.dumps(line.evidence))
        for value in ["a,b", "a;b", "a\tb", " ", "字" * 129, "\ud800", 42]:
            self.assertFalse(local.cell(value, line_id=True))
        self.assertTrue(local.cell("字" * 80))
        self.assertFalse(local.cell("字" * 81))
        wide = self.read("wide_ids")
        self.assertEqual([len(t["line_id"]) for t in wide.lines], [81, 128, 128])
        self.assertEqual(wide.evidence["skipped"]["unrepresentable"], 1)
        self.assertEqual(embedded.verify(wide)["matched_rows"], [2, 1, 0])
        largest = self.read("full_width", limit=32)
        self.assertEqual(embedded.verify(largest)["matched_rows"], [16, 16, 0])
        station = self.read("id_boundary", entry="stations")
        self.assertEqual(station.inputs["stations"], "opaque-1,假站")
        self.assertEqual(station.evidence["skipped"]["unrepresentable"], 1)

    def test_cross_instance_receipts_are_scoped_but_rows_and_requests_must_match(self):
        direct = self.read()
        other = deepcopy(direct)
        other.evidence["access"] = "gateway_mcp"
        other.evidence["receipts"][0]["reference"] = "0" * 64
        with self.assertRaises(ValueError):
            local.pair(direct, other)
        other.evidence["query_instance"] = "a" * 64
        for mismatch in (
            "snapshot",
            "batches",
            "projection",
            "normalized",
            "environment",
        ):
            copy = deepcopy(other)
            if mismatch == "batches":
                copy.batches = ("c" * 64, *copy.batches[1:])
            elif mismatch == "projection":
                copy.evidence["receipts"][0]["fields"] = ["NAME"]
            elif mismatch == "normalized":
                copy.rows = ()
            else:
                copy.evidence[mismatch] = "unknown"
            with self.assertRaises(ValueError):
                local.pair(direct, copy)
            self.assertNotIn("paired_contract", direct.evidence)
        local.pair(direct, other)
        self.assertEqual(direct.evidence["paired_references"][0], "0" * 64)
        self.assertNotEqual(direct.evidence["receipts"][0]["reference"], "0" * 64)
        self.assertFalse(any(d in json.dumps(direct.evidence) for d in direct.batches))

    def test_revision_coverage_and_denial_stop(self):
        for change in (
            "wrong_backend",
            "environment",
            "environment_drift",
            "partial",
            "unreadable",
            "changed_type",
            "denied",
            "version",
            "changed_ref",
            "other_service",
            "truncated",
            "duplicate",
            "unqualified",
            "repeat_id",
        ):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    self.read(change)
                if change in (
                    "wrong_backend",
                    "environment",
                    "partial",
                    "unreadable",
                    "changed_type",
                    "denied",
                ):
                    self.assertFalse(self.executed)
                elif change in ("version", "changed_ref", "other_service", "repeat_id"):
                    self.assertEqual(self.executed, ["line"])
        for k, n in [
            ("risk", 2),
            ("status", 12),
            ("circuits", False),
            ("circuits", 0),
            ("stations", 33),
        ]:
            with self.assertRaises(ValueError):
                self.read(entry=k, limit=n)
            self.assertFalse(self.scope)

    def test_rebuilt_wheel_with_the_same_version_cannot_reuse_installed_code(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "fixture-0.1.2-py3-none-any.whl"
            script = Path(tmp) / "service.py"
            script.write_bytes(b"original")

            def build(content):
                with ZipFile(path, "w") as archive:
                    archive.writestr(str(script), content)
                return release.pin(path)

            first = build(script.read_bytes())
            second = build(b"updated")
            self.assertNotEqual(first.parent, second.parent)
            with patch.object(release, "distribution") as current:
                provider = current.return_value
                provider.version = "0.1.2"

                class File:
                    suffix = ".py"

                    def __str__(self):
                        return str(script)

                    def read_binary(self):
                        return script.read_bytes()

                provider.files = [File()]
                provider.read_text.return_value = json.dumps(dict(url=first.as_uri()))
                self.assertEqual(
                    release.installed("fixture", "0.1.2")[0], first.parent.name
                )
                provider.read_text.return_value = json.dumps(dict(url=second.as_uri()))
                with self.assertRaisesRegex(ValueError, "differs"):
                    release.installed("fixture", "0.1.2")
                script.write_bytes(b"updated")
                self.assertEqual(
                    release.installed("fixture", "0.1.2")[0], second.parent.name
                )
                second.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "content-pinned"):
                    release.installed("fixture", "0.1.2")

    def test_supplied_wheels_only_write_to_the_content_cache(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "local cache"
            first, second = root / "approved one", root / "approved two"
            name = "fixture-0.1.2-py3-none-any.whl"
            for folder in (first, second):
                folder.mkdir()
                (folder / name).write_bytes(folder.name.encode())
            old = release.pin(first / name, cache)
            new = release.pin(second / name, cache)
            self.assertNotEqual(old.parent, new.parent)
            self.assertEqual(old, release.pin(first / name, cache))
            for path, folder in ((old, first), (new, second)):
                self.assertEqual(path.parent.parent, cache)
                self.assertEqual(path.read_bytes(), folder.name.encode())
                self.assertEqual(list(folder.iterdir()), [folder / name])
            with self.assertRaises(FileNotFoundError):
                release.pin(first / "absent.whl", cache)
            old.write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "content changed"):
                release.pin(first / name, cache)
            self.assertEqual(old.read_bytes(), b"corrupt")
            other_cache = root / "other cache"
            other_cache.mkdir()
            (other_cache / new.parent.name).symlink_to(second, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "cache destination"):
                release.pin(second / name, other_cache)

    def test_only_an_enumerated_local_sqlite_profile(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            path = folder / "input.json"
            paths = {}
            for label in ("data", "metadata"):
                file = folder / (label + ".sqlite")
                file.touch()
                paths[label + "_path"] = str(file)
            doc = dict(
                paths,
                schema="DEMO",
                driver="sqlite",
                source_id="local-business-copy",
                data_environment="historical_copy",
                allowed_tables=["A"],
            )
            path.write_text(json.dumps(doc))
            path.chmod(0o600)
            self.assertEqual(configuration(path)["allowed_tables"], ["DEMO.A"])
            for changes in [
                dict(driver="dameng"),
                dict(data_environment="live_production"),
                dict(credentials_file="private"),
                dict(allowed_tables=["*"]),
                dict(allowed_tables=["A", "A"]),
                dict(data_path="/dev/null"),
            ]:
                path.write_text(json.dumps(dict(doc, **changes)))
                with self.assertRaises(ValueError):
                    configuration(path)
            path.write_text(json.dumps(doc))
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                configuration(path)
