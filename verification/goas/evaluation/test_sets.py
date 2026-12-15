"""Collection controls. Only synthetic JARs, no LLM and no provider calls."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from analyzer import contextual as ctx, grounding, metrics, name_scope
from analyzer.field import encode
from analyzer.receive import unpack
from analyzer.semantic import annotations, contextual_data
from analyzer.store import save, selected_units
from verification.synthetic_trials import install
from workbench.drafts import Drafts
from workbench.explore import GraphReader
from workbench.impact import compare
from . import lineage
from .lineage import offline_audit
from .returns import FIXTURE
from .set_trials import compare_cases
from .sets import (
    ENTRY,
    HELPER,
    POINTS,
    BOUNDARIES,
    CHANGES,
    contracts,
    scan,
    jars,
    reference,
    reproduce,
)


class CollectionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.raw, cls.inputs = contracts()
        cls.runs = {}
        for tag, edit in CHANGES.items():
            folder = cls.root / tag
            paths = jars(folder, edit)
            report, program = scan(folder, paths)
            cls.runs[tag] = (report, program, reference(folder, paths))
        cls.report, cls.program, cls.base = cls.runs["base"]
        cls.index = next(
            i for i, u in enumerate(cls.report["units"]) if u["entry"] == ENTRY
        )

    def model_input(self, report=None, inputs=None):
        if report is None:
            report = self.report
        data = contextual_data(report, "", True)
        metrics.attach(report, self.raw, inputs, data)
        grounding.prepare(report, data, self.raw, inputs)
        return ctx.context_for(
            data, ctx.paths(report), [self.index], ctx.project_catalog(self.raw), {}, {}
        )

    def test_all_outputs_and_version_deltas(self):
        self.assertEqual(len(self.base), 24)
        self.assertEqual(self.base[POINTS.index((5, "A", "B"))], "D1,L1")
        self.assertEqual(self.base[POINTS.index((6, "A", "B"))], "D1")
        self.assertEqual(self.base[POINTS.index((6, "B", "A"))], "L1,L2")
        for key, expected in [
            ("base", 0),
            ("exclusive", 5),
            ("inclusive", 6),
            ("reverse", 17),
            ("exclude", 24),
        ]:
            report, program, out = self.runs[key]
            self.assertEqual(len(report["units"]), 10)
            self.assertEqual(len(report["calls"]), 44)
            self.assertEqual(reproduce(program, self.inputs), out)
            self.assertEqual(
                sum(x != y for x, y in zip(out, self.base, strict=True)), expected
            )
            changes = compare(self.program, program)["units"]
            self.assertEqual(
                [u["entry"] for u in changes if u["status"] == "direct"],
                [ENTRY] if expected else [],
            )
            if key in ("exclusive", "inclusive"):
                row = next(u for u in changes if u["entry"] == ENTRY)
                (predicate,) = [c for c in row["changes"] if c["kind"] == "predicate"]
                self.assertEqual(predicate["before"]["source"]["method"], HELPER)
                self.assertEqual(
                    predicate["before"]["source"]["offset"],
                    69 if key == "exclusive" else 80,
                )
            (group,) = metrics.verify(report, self.raw, self.inputs)["collections"]
            self.assertEqual(
                group["membership"], "not_contains" if key == "exclude" else "contains"
            )
            self.assertTrue(group["unique"] and group["ordered"])

    def test_duplicates_empty_sources_and_short_circuit(self):
        results = ["D,M,P", "", "D,P", "<number>", "", "<index>", "", "<number>"]
        folder = self.root / "base"
        for rows, expected in zip(BOUNDARIES, results, strict=True):
            points = [(5, "A", "B")]
            self.assertEqual(reference(folder, jars(folder), rows, points), [expected])
            self.assertEqual(
                reproduce(self.program, self.inputs, rows, points), [expected]
            )

    def test_no_guesses_on_unverified_helpers_or_unrelated_operations(self):
        for tag, change in [
            ("or", ("domain", "r[1].equals(from) &&", "r[1].equals(from) ||")),
            (
                "clear",
                ("service", "        return ids;", "        ids.clear(); return ids;"),
            ),
            ("mutated", ("domain", "ids.add(r[0]);", "ids.add(r[0].trim());")),
        ]:
            folder = self.root / tag
            report, program = scan(folder, jars(folder, change))
            self.assertIn("gap", report["returns"][ENTRY])
            self.assertFalse(
                self.model_input(report, self.inputs)["candidates"][0]["allow_title"]
            )
            self.assertFalse(
                metrics.verify(report, self.raw, self.inputs)["collections"]
            )
            with self.assertRaisesRegex(ValueError, "unresolved"):
                reproduce(program, self.inputs)
            row = next(
                x
                for x in compare(self.program, program)["units"]
                if x["entry"] == ENTRY
            )
            self.assertEqual(row["status"], "unassessed")
            self.assertFalse(program["executable"])

    def test_bound_sources_not_method_names(self):
        for tag in CHANGES:
            report = self.runs[tag][0]
            request = self.model_input(report, self.inputs)
            self.assertNotIn("goas/", json.dumps(request))
            self.assertIn("set_legend", request)
            c = request["candidates"][0]
            self.assertTrue(c["allow_title"])
            self.assertEqual(
                set(c["catalog_hits"]), {"line", "member", "dcline", "history"}
            )
            self.assertIn(
                "送端 = 入口参数 " + ("2" if tag == "reverse" else "1"),
                c["entry_evidence"]["filter"],
            )
            (group,) = c["synthetic_collections"]
            self.assertEqual(len(group["reads"]), 11)
            self.assertEqual(len({r["code"] for r in group["reads"]}), 8)
            self.assertTrue(
                all(
                    r["path"][-1] in report["units"][self.index]["site_ids"]
                    for r in group["reads"]
                )
            )
        self.assertFalse(self.model_input()["candidates"][0]["allow_title"])
        self.assertFalse(
            self.model_input(
                self.report, contracts(Path(__file__).parents[1] / "values")[1]
            )["candidates"][0]["allow_title"]
        )
        folder = self.root / "lost-key"
        report, _ = scan(folder, jars(folder), [k for k in FIXTURE if k != "history"])
        with self.assertRaisesRegex(ValueError, "allowed data key"):
            metrics.verify(report, self.raw, self.inputs)

    def test_incompatible_fields_and_forged_patterns(self):
        for key, error in [
            ("dc", "incompatible collection keys"),
            ("end", "incompatible filter domains"),
        ]:
            inputs = deepcopy(self.inputs)
            source = "dc" if key == "dc" else "history"
            index = 0 if key == "dc" else 4
            row = next(x for x in inputs["rows"]["sources"] if x["key"] == source)
            info = next(
                x
                for x in inputs["dictionary"]["attributes"]
                if x["key"] == source and x["column"] == index
            )
            row["columns"][index]["domain"] = info["domain"] = "other"
            with self.assertRaisesRegex(ValueError, error):
                metrics.verify(self.report, self.raw, inputs)
        data = json.loads((self.root / "base/collection.json").read_text())["payload"]
        for method, alter in [
            (HELPER, lambda x: x["tests"][0].update(param=True)),
            (HELPER, lambda x: x["tests"][0].update(column=3)),
            (HELPER, lambda x: x["tests"][2].update(test=80)),
            (ENTRY, lambda x: x.update(insert=127)),
            (ENTRY, lambda x: x.update(arguments=[0, 2, True])),
            (ENTRY, lambda x: x.update(sources=[34, 34, 54])),
            (ENTRY, lambda x: x.update(raw="do not accept this")),
        ]:
            forged = deepcopy(data)
            alter(forged["collections"][method])
            with self.assertRaises(ValueError):
                unpack(
                    encode(
                        dict(payload=forged, sha256=sha256(encode(forged)).hexdigest())
                    )
                )

    def test_title_scope_views_outputs_separately_from_filter(self):
        c = self.model_input(self.report, self.inputs)["candidates"][0]
        scope = c["result_scope"]
        self.assertEqual(set(scope["outputs"]), {"line", "dcline", "member"})
        self.assertEqual(set(scope["required_refs"]), set(c["catalog_hits"]))
        for title, reason in [
            ("断面成员设备查询", "subset"),
            ("直流线路、断面成员标识合并", "subset"),
            ("ＤＣＬＩＮＥ、ＭＥＭＢＥＲ 设备合并", "subset"),
            ("所有设备筛选", "operation"),
            ("线路、直流线路、断面成员标识合并", None),
            ("多路标识合并去重", None),
        ]:
            self.assertEqual(name_scope.conflict(scope, dict(title=title)), reason)
        self.assertEqual(
            name_scope.conflict(
                scope, dict(title="多路合并", catalog_refs=list(scope["outputs"]))
            ),
            "citations",
        )
        scope["outputs"]["line"] = scope["outputs"]["dcline"]
        self.assertEqual(
            name_scope.conflict(scope, dict(title="直流线路合并")), "ambiguous"
        )

    def test_one_review_only_replay_and_withheld_title(self):
        abstain = lineage.abstain
        attempts = []

        def response(request):
            rows = abstain(request)
            for item in rows["items"]:
                if item["id"] != self.index:
                    continue
                retry = "scope_conflicts" in request
                attempts.append(retry)
                if retry:
                    self.assertEqual(len(rows["items"]), 1)
                    self.assertEqual(request["scope_conflicts"][0]["reason"], "subset")
                item.update(
                    title=second if retry else "断面成员设备查询",
                    decision="suggest",
                    catalog_refs=["member", "line", "dcline", "history"],
                )
            return rows

        for second, reason in [("线路设备合并", "subset"), ("标识合并去重", None)]:
            attempts.clear()
            with patch.object(lineage, "abstain", response):
                audit = offline_audit(self.report, self.raw, self.inputs, grounded=True)
            self.assertEqual(attempts, [False, True])
            notes, details = annotations(self.report, audit, self.raw)
            self.assertEqual(ENTRY in notes["notes"], reason is None)
            info = details[ENTRY]
            self.assertEqual(info["title_check"]["first_conflict"], "subset")
            self.assertEqual(info["title_check"]["reason"], reason)
            self.assertEqual(info["decision"], "abstain" if reason else "suggest")
            self.assertEqual(audit["items"][self.index]["title"], second)
            for k in ("scope_review", "scope_policy"):
                broken = deepcopy(audit)
                del broken[k]
                with self.assertRaises(ValueError):
                    annotations(self.report, broken, self.raw)
            first = next(
                s["scope_review"] for s in audit["stages"] if "scope_review" in s
            )
            first["original"][0]["title"] = "直流线路"
            with self.assertRaises(ValueError):
                annotations(self.report, audit, self.raw)

    def test_ledger_projection_field_search_and_revocation(self):
        report = self.report
        audit = offline_audit(report, self.raw, self.inputs, grounded=True)
        annotations(report, audit, self.raw)
        check = metrics.verify(report, self.raw, self.inputs)
        self.assertIn("起始日 ≤ 入口参数 0", audit["items"][self.index]["basis"])
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            save(report, directory, "lab", audit=audit, catalog=self.raw)
            db = Drafts(directory)

            def view():
                return next(
                    v
                    for x in db.list()
                    if (v := db.expressions(db.get(x["id"])))["entry"] == ENTRY
                )

            self.assertNotIn("attributes", view()["derived"])
            metrics.install(directory, check)
            item = view()
            self.assertIn("送端[1]", item["trees"][1]["formula"])
            self.assertEqual(len(item["derived"]["attributes"]), 11)
            self.assertTrue(
                any(
                    r["key"] == "synthetic_fields"
                    for r in item["review"]["checks"]["records"]
                )
            )
            reader = GraphReader(db)
            for query in (
                "GOAS.HIST_ID",
                "GOAS.BEGIN_DAY",
                "GOAS.LINE_ID",
                "GOAS.MEMBER_ID",
                "GOAS.DC_ID",
            ):
                self.assertEqual(
                    reader.read(dict(scope="draft", kind="unit", query=query))[
                        "matches"
                    ]["total"],
                    1,
                    query,
                )
            unit = next(
                n
                for n in reader.graph["nodes"]
                if n.get("derived", {}).get("entry") == ENTRY
            )
            links = [
                e
                for e in reader.graph["edges"]
                if e["source"] == unit["id"] and e.get("catalog_basis")
            ]
            self.assertEqual(len(links), 4)
            self.assertNotIn(
                "有功潮流", {name for e in links for name in e["catalog_fields"]}
            )
            draft = db.get(unit["draft"])
            draft["document"]["knowledge"]["evidence"] = [
                e
                for e in draft["document"]["knowledge"]["evidence"]
                if e["project"] != "AKG-Catalog"
            ]
            self.assertNotIn("attributes", db.expressions(draft)["derived"])

    def test_select_same_report_with_all_downstream_units(self):
        report = self.report
        for entries in ([], [ENTRY, ENTRY], [ENTRY.split(":")[0]], [" "], ["unknown"]):
            with self.assertRaisesRegex(ValueError, "JVM entry"):
                selected_units(report, entries)
        units = selected_units(report, ["goas/Analysis.risk:()Ljava/lang/String;"])
        self.assertEqual(
            {u["entry"].split(".")[1].split(":")[0] for u in units},
            {"flow", "margin", "balance", "heavy", "risk"},
        )
        audit = offline_audit(report, self.raw, self.inputs, grounded=True)
        folder = self.root / "base"
        ir, trial = compare_cases(folder, jars(folder), report, self.program, "lab")
        self.assertEqual(ir["entry"], ENTRY)
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)

            def choose():
                return save(
                    report,
                    directory,
                    "lab",
                    audit=audit,
                    catalog=self.raw,
                    entries=[ENTRY],
                )

            self.assertEqual(choose()["inserted"], 1)
            self.assertEqual(choose()["existing"], 1)
            db = Drafts(directory)
            (draft,) = db.list()
            before = db.get(draft["id"])
            metrics.install(directory, metrics.verify(report, self.raw, self.inputs))
            with self.assertRaisesRegex(ValueError, "matching"):
                install(directory, "lab", report, [dict(trial, observed="f" * 64)])
            self.assertEqual(install(directory, "lab", report, [trial]), 1)
            self.assertEqual(install(directory, "lab", report, [trial]), 0)
            self.assertEqual(db.get(draft["id"]), before)
            view = db.expressions(before)
            self.assertEqual(view["derived"]["result_scope"]["filters"], ["历史记录"])
            checks = {r["key"]: r for r in view["review"]["checks"]["records"]}
            self.assertEqual(checks["title_scope"]["status"], "unknown")
            self.assertEqual(checks["synthetic_trial"]["counts"]["matched"], 32)
            self.assertEqual(checks["business_approval"]["status"], "unknown")
            broken = deepcopy(audit)
            # A single selected entry must not bypass verification of the whole audit.
            broken["items"][0]["basis"] = "changed"
            with self.assertRaises(ValueError):
                save(
                    report,
                    directory,
                    "other",
                    audit=broken,
                    catalog=self.raw,
                    entries=[ENTRY],
                )
            self.assertEqual(len(db.list()), 1)
