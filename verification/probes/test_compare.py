"""Different deliveries, duplicate measurements and competing field interpretations."""

from copy import deepcopy
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from akg.knowledge import digest
from analyzer.operator_compare import INPUT, compare, assess_holdout
from . import scan_trials, variants
from .fixture import Fixture, sets, tool


def export(root, name, package, report, catalog, inputs):
    base = root / name
    base.mkdir()
    item = dict(
        package=package.relative_to(root).as_posix(), sha256=report["package_sha256"]
    )
    for field, value in dict(report=report, catalog=catalog, **inputs).items():
        file = base / (field + ".json")
        file.write_text(json.dumps(value, ensure_ascii=False))
        item[field] = file.relative_to(root).as_posix()
    return item


def renamed_identifier(root, item, name):
    changed = json.loads((root / item["dictionary"]).read_text())
    attr = next(a for a in changed["attributes"] if a["code"] == "GOAS.LINE_ID")
    attr["code"] = "TEST.OTHER_ID"
    path = root / f"{name}.json"
    path.write_text(json.dumps(changed, ensure_ascii=False))
    return dict(item, dictionary=path.name)


def prepare(root):
    base = root / "main"
    base.mkdir()
    v7 = Fixture(base)
    v6 = v7.for_version(6)
    scans = {}
    for env, version, name in [(v7, "states", "v7"), (v6, "functions", "v6")]:
        scans[name] = export(
            root, name, base / f"{version}.json", env.report, env.catalog, env.inputs
        )
    for kind, loops in (("stream", False), ("loop", True)):
        folder = root / ("raw-" + kind)
        report, catalog, inputs = variants.scan(folder, v6, loops=loops)
        package = folder / ("ordered.json" if loops else "functions.json")
        scans[kind + "_all"] = export(
            root, kind + "-full", package, report, catalog, inputs
        )
        single = variants.single_reader(package, report)
        scans[kind] = export(root, kind, package, single, catalog, inputs)
        if not loops:
            continue
        scans["conflict"] = renamed_identifier(root, scans["loop"], "changed")
        repacked = root / "repacked"
        repacked.mkdir()
        other = repacked / "new-name.jar"
        with ZipFile(folder / "filters.jar") as src, ZipFile(other, "x") as dst:
            for member in src.namelist():
                dst.writestr(ZipInfo(member), src.read(member))
            dst.writestr(ZipInfo("META-INF/notice.txt"), b"Synthetic repackage only")
        wrapped, _ = sets.scan(repacked, dict(v6.paths, web=other), loops=True)
        pkg = repacked / "ordered.json"
        scans["repacked"] = export(
            root, "copy", pkg, variants.single_reader(pkg, wrapped), catalog, inputs
        )
    for scope in ("v6", "stream"):
        scans[scope + "_other"] = renamed_identifier(
            root, scans[scope], scope + "-other"
        )
    return scans


def index(root, records):
    path = root / "scans.json"
    path.write_text(json.dumps(dict(schema=INPUT, scans=records)))
    return path


def original(result):
    (row,) = [
        item
        for item in result["groups"]
        if item["definition"]["operation"] == "eq"
        and item["definition"]["input"]["unit"] == "kV"
        and item["roles"]["projection"]["code"] == "GOAS.LINE_ID"
    ]
    return row


class ScanComparison(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.items = prepare(cls.root)

    def compare(self, *names):
        return compare(index(self.root, [self.items[n] for n in names]))

    def test_same_input_changed_flags_and_repacked_class_do_not_add_callers(self):
        first = self.compare("v6", "v7", "v7")
        self.assertEqual(first["duplicates"], 1)
        candidate = original(first)
        self.assertEqual(candidate["packages"], 2)
        self.assertEqual(candidate["entries"], 1)
        self.assertEqual(candidate["status"], "single_entry")
        loops = self.compare("loop", "loop_all", "repacked", "loop")
        candidate = original(loops)
        self.assertEqual(len(loops["scans"]), 3)
        self.assertEqual(candidate["packages"], 2)
        self.assertEqual(candidate["status"], "same_caller")
        self.assertEqual(candidate["entries"], 2)
        self.assertEqual(candidate["entry_builds"], 2)
        self.assertEqual(len(candidate["sources"]), 6)
        self.assertEqual(len({s["artifact"] for s in candidate["sources"]}), 2)
        self.assertEqual(len({s["class_sha256"] for s in candidate["sources"]}), 1)

    def test_distinct_callers_are_review_clues_only(self):
        partial = self.compare("v6", "loop_all", "stream_all")
        row = original(partial)
        self.assertEqual((row["callers"], row["complete_callers"]), (3, 1))
        self.assertEqual(row["status"], "incomplete_coverage")
        members = ["v6", "stream", "loop", "v7", "loop_all", "repacked", "loop"]
        result = self.compare(*members)
        self.assertEqual(digest(result), digest(self.compare(*reversed(members))))
        self.assertEqual(result["source_check"], "replayed")
        self.assertFalse(result["executable"] or result["published"])
        self.assertEqual(len(result["groups"]), 4)
        self.assertFalse(result["conflicts"])
        row = original(result)
        self.assertEqual(
            (row["entries"], row["callers"], row["complete_callers"]), (5, 3, 3)
        )
        self.assertEqual(len(row["readers"]), 1)
        self.assertEqual(row["forms"], ["loop", "stream"])
        self.assertEqual(row["status"], "multiple_callers")
        self.assertFalse(
            any(g["executable"] or g["published"] for g in result["groups"])
        )

    def test_same_class_and_entry_with_inconsistent_binding_is_withheld(self):
        result = self.compare("v6", "loop", "stream", "conflict")
        self.assertEqual(len(result["conflicts"]), 4)
        self.assertEqual(original(result)["status"], "binding_conflict")
        for item in result["conflicts"]:
            self.assertEqual(len(item["operators"]), 2)

    def holdout(self, training, held):
        source = index(self.root, [self.items[k] for k in training])
        basis = source.replace(self.root / "basis.json")
        other = index(self.root, [self.items[k] for k in held])
        with patch(
            "workbench.selector_template.matches",
            side_effect=AssertionError("must not consult selected tool"),
        ):
            return assess_holdout(basis, other)

    def test_held_out_cli_needs_neither_template_nor_runtime(self):
        basis = index(self.root, [self.items["loop"], self.items["stream"]])
        basis = basis.replace(self.root / "held-basis.json")
        reserve = index(self.root, [self.items["v6"]])
        repo = Path(__file__).resolve().parents[2]
        code = """
import os, sys
sys.path[:0] = [sys.argv.pop(1), sys.argv.pop(1)]
os.environ["PATH"] = ""
sys.modules["workbench.selector_template"] = None
sys.modules["verification"] = None
from analyzer.operator_compare import main
main()
assert "workbench.observations" not in sys.modules
assert "mcp" not in sys.modules
"""
        output = tool(
            [
                sys.executable,
                "-I",
                "-S",
                "-c",
                code,
                repo,
                repo / "src",
                "--scans",
                basis,
                "--holdout",
                reserve,
            ]
        )
        outcome = json.loads(output)
        self.assertEqual(outcome, assess_holdout(basis, reserve))
        self.assertEqual(outcome["proposal_sha256"], digest(outcome["proposal"]))
        self.assertEqual(len(outcome["proposal"]["candidates"]), 4)

    def test_proposals_do_not_consult_a_template_or_the_reserved_class(self):
        for a, b, reserved, expected in (
            ("v6", "stream", "loop", 1),
            ("loop", "v6", "stream", 1),
            ("stream", "loop", "v6", 4),
        ):
            with self.subTest(reserved=reserved):
                outcome = self.holdout([a, b], [reserved])
                self.assertEqual(outcome, self.holdout([b, a], [reserved]))
                proposed = outcome["proposal"]["candidates"]
                self.assertEqual(len(proposed), expected)
                self.assertEqual(outcome["matched_definitions"], 1)
                self.assertEqual(
                    outcome["matched_entries"], 1 if reserved == "v6" else 2
                )
                self.assertFalse(outcome["published"] or outcome["executable"])
                self.assertFalse(outcome["runtime_verified"])
                found = [
                    r for r in outcome["results"] if r["status"] == "new_caller_match"
                ]
                self.assertEqual(len(found), 1)
                self.assertEqual(len(found[0]["shared_readers"]), 1)
                (winner,) = [
                    c for c in proposed if c["operator"] == found[0]["operator"]
                ]
                self.assertEqual(winner["definition"]["operation"], "eq")
                self.assertEqual(winner["roles"]["condition"]["code"], "GOAS.VOLTAGE")
                self.assertEqual(winner["roles"]["projection"]["code"], "GOAS.LINE_ID")
                self.assertEqual(len({s["owner"] for s in winner["sources"]}), 2)
                self.assertEqual(
                    sum(r["status"] == "no_static_match" for r in outcome["results"]),
                    expected - 1,
                )

    def test_holdout_stays_independent_with_missing_anchors_and_conflicts(self):
        basis = ["v6", "stream"]
        ok = self.holdout(basis, ["loop"])
        partial = self.holdout(basis, ["loop_all"])
        conflict = self.holdout(basis, ["loop", "conflict"])
        duplicate = self.holdout(basis, ["loop", "repacked", "loop"])
        for outcome in (partial, conflict, duplicate):
            self.assertEqual(ok["proposal"], outcome["proposal"])
            self.assertEqual(ok["proposal_sha256"], outcome["proposal_sha256"])
        self.assertEqual(partial["results"][0]["status"], "incomplete_coverage")
        self.assertEqual(conflict["results"][0]["status"], "binding_conflict")
        self.assertFalse(partial["matched_definitions"] or conflict["matched_entries"])
        self.assertEqual(duplicate["matched_entries"], 2)
        for training, reserve in (
            (["loop", "repacked"], ["stream"]),
            (["v6", "loop_all"], ["stream"]),
        ):
            self.assertFalse(self.holdout(training, reserve)["proposal"]["candidates"])
        # The alternative identifier was not rebound. Blocking the entire scan
        # would erase that independent hypothesis, which the holdout does not support.
        alt = self.holdout(["loop", "conflict", "stream"], ["v6"])
        (proposal,) = alt["proposal"]["candidates"]
        self.assertEqual(proposal["roles"]["projection"]["code"], "TEST.ALT")
        self.assertEqual(alt["results"][0]["status"], "no_static_match")
        self.assertTrue(
            all(
                row["reason"] == "binding_conflict"
                for row in alt["proposal"]["deferred"]
            )
        )
        for train, held in ((["v6", "stream"], ["v7"]), (["loop"], ["repacked"])):
            with self.assertRaisesRegex(ValueError, "overlap"):
                self.holdout(train, held)

    def test_only_exact_revisions_reuse_a_trial(self):
        names = ("v6", "stream", "loop", "v7", "loop_all", "repacked", "loop")
        comparison = self.compare(*names)
        result = scan_trials.run(comparison)
        trial = result["trial"]
        self.assertEqual(result["comparison"], digest(comparison))
        self.assertEqual(result["matched_entries"], 5)
        self.assertEqual(len(result["excluded_operators"]), 3)
        self.assertFalse(result["executable"] or result["published"])
        self.assertEqual(
            result["status_counts"],
            dict(matched=5, incomplete_coverage=2, no_matching_trial=3),
        )
        self.assertEqual(
            result, scan_trials.review(self.compare(*reversed(names)), trial)
        )
        self.assertEqual(
            {k: b["cases"] for k, b in trial["batches"].items()},
            dict(original=8, stream=24, loop=48),
        )
        for row in result["sources"]:
            if row["status"] != "matched":
                self.assertIsNone(row["batch"])
                continue
            batch = trial["batches"][row["batch"]]
            self.assertEqual(batch["report"], row["report"])
            self.assertIn(row["candidate"], batch["candidates"])
            self.assertEqual(batch["mcp"]["revision"], trial["revision"])
        limited = scan_trials.review(self.compare("stream_all", "loop_all"), trial)
        self.assertEqual(limited["status_counts"], dict(incomplete_coverage=4))
        self.assertEqual(limited["matched_entries"], 0)
        conflict = scan_trials.review(
            self.compare("v6", "loop", "stream", "conflict"), trial
        )
        self.assertEqual(conflict["status_counts"], dict(matched=3, binding_conflict=2))
        self.assertTrue(all(s["batch"] != "loop" for s in conflict["sources"]))
        for key in (
            "archive",
            "revision",
            "name",
            "authorized",
            "confirmed",
            "rejected",
        ):
            changed = deepcopy(trial)
            changed["batches"]["stream"]["mcp"][key] = "wrong"
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "mixed"):
                scan_trials.review(comparison, changed)

    def test_no_selected_role_never_builds_an_archive(self):
        with patch.object(scan_trials, "trials") as driver:
            result = scan_trials.run(self.compare("conflict"))
        driver.assert_not_called()
        self.assertIsNone(result["trial"])
        self.assertFalse(result["sources"])
        self.assertEqual(result["template_entries"], 0)

    def test_holdout_without_matching_roles_does_not_run_the_fixture(self):
        for basis, held, status in (
            (["v6", "stream"], ["loop_all"], "incomplete_coverage"),
            (["v6", "stream"], ["loop", "conflict"], "binding_conflict"),
            (["loop", "conflict", "stream"], ["v6"], "no_static_match"),
            (["v6_other", "stream_other"], ["conflict"], "unsupported_definition"),
        ):
            with (
                self.subTest(status=status),
                patch.object(scan_trials, "fresh_trial") as driver,
            ):
                assessment = self.holdout(basis, held)
                result = scan_trials.run_holdout(assessment)
                driver.assert_not_called()
                self.assertIsNone(result["trial"])
                self.assertEqual(result["status_counts"], {status: 1})
                self.assertEqual(
                    assessment["matched_definitions"],
                    int(status == "unsupported_definition"),
                )
        assessment["proposal"]["candidates"].clear()
        with self.assertRaisesRegex(ValueError, "changed proposal"):
            scan_trials.run_holdout(assessment)

    def test_holdout_compares_each_side_and_never_inherits_trial_evidence(self):
        initial = self.holdout(["stream", "loop"], ["v6"])
        baseline = scan_trials.run_holdout(initial)
        trial = baseline["trial"]
        self.assertEqual(
            baseline["status_counts"], dict(all_matched=1, no_static_match=3)
        )
        self.assertFalse(baseline["executable"] or baseline["published"])
        self.assertEqual(baseline["assessment"], digest(initial))
        self.assertEqual(baseline["proposal_sha256"], digest(initial["proposal"]))
        for basis, held, matched, expected, status in (
            (["stream", "loop"], ["v6"], (4, 1), (4, 1), "all_matched"),
            (["v6", "stream"], ["loop"], (3, 2), (3, 2), "all_matched"),
            (["v6", "loop"], ["stream"], (3, 2), (3, 2), "all_matched"),
            (["v7", "stream"], ["loop"], (2, 2), (3, 2), "partial"),
            (["v6", "stream"], ["repacked"], (3, 0), (3, 2), "partial"),
            (["v6", "stream"], ["loop", "repacked", "loop"], (3, 2), (3, 4), "partial"),
        ):
            with (
                self.subTest(basis=basis, held=held),
                patch.object(scan_trials, "fresh_trial", return_value=trial) as driver,
            ):
                assessment = self.holdout(basis, held)
                result = scan_trials.run_holdout(assessment)
                driver.assert_called_once_with()
                (item,) = [r for r in result["results"] if "basis" in r]
                self.assertEqual(item["status"], status)
                self.assertEqual(item["operator"], trial["operator"])
                for i, side in enumerate(("basis", "holdout")):
                    rows = item[side]["sources"]
                    self.assertEqual(len(rows), expected[i])
                    self.assertEqual(item[side]["matched"], matched[i])
                    if matched[i] == 0:
                        self.assertEqual(item[side]["status"], "missing")
                    for row in rows:
                        batches = [
                            name
                            for name, b in trial["batches"].items()
                            if row["report"] == b["report"]
                            and row["revision"] in b["candidates"]
                        ]
                        self.assertEqual(
                            batches, [row["batch"]] if row["batch"] else []
                        )

    def test_mixed_package_or_uncontrolled_path_stops_the_batch(self):
        for field, bad in [
            ("package", self.items["loop"]["package"]),
            ("report", self.items["loop"]["report"]),
            ("sha256", "0" * 64),
            ("catalog", "../outside.json"),
            ("dictionary", "/etc/hosts"),
            ("rows", "."),
        ]:
            change = dict(self.items["stream"])
            change[field] = bad
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(ValueError, "scan 2"),
            ):
                compare(index(self.root, [self.items["loop"], change]))
