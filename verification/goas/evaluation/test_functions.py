"""Functional linkage controls use only the fixed synthetic code. No model or provider."""

from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from analyzer import bootstrap as bs, contextual as ctx, grounding, metrics, semantic
from analyzer.field import encode
from analyzer.logic import derive
from analyzer.receive import unpack
from analyzer.store import save
from verification.synthetic_trials import install
from workbench.drafts import Drafts
from workbench.explore import GraphReader
from workbench.impact import compare
from .function_inputs import contracts
from .function_trials import compare_cases
from .functions import VARIANTS, ENTRIES, CASES, reference, reproduce
from .lineage import offline_audit
from .sets import jars, scan
from .verify import ROOT

STATION, LINE, LOAD = ENTRIES


class PipelineTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.catalog, cls.inputs = contracts()
        cls.runs = {}
        for key, edit in VARIANTS.items():
            folder = cls.root / key
            paths = jars(folder, ("service", *edit) if edit else None)
            report, program = scan(folder, paths, functions=True)
            cls.runs[key] = (report, program, reference(folder, paths))
        cls.report, cls.program, cls.expected = cls.runs["base"]
        cls.package = cls.root / "base/functions.json"
        cls.payload = json.loads(cls.package.read_text())["payload"]

    def request(self, report, inputs):
        data = semantic.contextual_data(report, "", True)
        metrics.attach(report, self.catalog, inputs, data)
        grounding.prepare(report, data, self.catalog, inputs)
        ids = [i for i, u in enumerate(report["units"]) if u["entry"] in ENTRIES]
        req = ctx.context_for(
            data, ctx.paths(report), ids, ctx.project_catalog(self.catalog), {}, {}
        )
        self.assertNotIn("goas/", json.dumps(req))
        self.assertNotIn("lambda$", json.dumps(req))
        return {report["units"][c["id"]]["entry"]: c for c in req["candidates"]}

    def test_package_receipt_and_no_jdk_receiver(self):
        content = self.package.read_bytes()
        self.assertEqual(self.payload["schema"], "akg.field/6")
        output = subprocess.check_output(
            [
                sys.executable,
                "-m",
                "analyzer.receive",
                self.package,
                "--sha256",
                sha256(content).hexdigest(),
                "--anchors",
                ROOT / "anchors.txt",
                "--external",
                "dcloud/",
                "--external",
                "com/alibaba/",
            ],
            env=dict(os.environ, PATH=""),
        )
        self.assertEqual(json.loads(output), self.report)
        self.assertEqual(len(self.report["calls"]), 44)
        self.assertEqual(len(self.report["units"]), 10)
        self.assertFalse(self.report["gaps"])
        self.assertFalse(self.report["executable"])
        self.assertEqual(
            [
                (s["role"], s["offset"], s["consumer"], s.get("captures"))
                for s in self.report["functions"]["sites"]
            ],
            [
                ("filter", 13, 18, [0]),
                ("map", 23, 28, []),
                ("sum", 58, 63, None),
                ("map", 12, 17, []),
            ],
        )
        self.assertTrue(all("lambda$" not in s["callee"] for s in self.report["calls"]))
        for entry in ENTRIES:
            unit = next(
                u for u in self.program["units"] if u["logic"]["entry"] == entry
            )
            self.assertTrue(
                any(c["kind"] == "function" for c in unit["logic"]["clauses"])
            )
            self.assertFalse(unit["checks"]["complete"] or unit["logic"]["executable"])

    def test_independent_outputs_and_mutants(self):
        self.assertEqual(self.expected[0][:2], ("S1:North,S2:South", "L1,L3"))
        self.assertEqual(self.expected[3], ("", "", ""))
        self.assertEqual(self.expected[7], ("<index>",) * 3)
        self.assertEqual(self.expected[8][1:], ("<number>",) * 2)
        self.assertEqual(len(CASES), 12)
        for tag, counts in [
            ("base", (0, 0, 0)),
            ("order", (8, 0, 0)),
            ("condition", (0, 2, 0)),
            ("scale", (0, 0, 8)),
            ("max", (0, 0, 7)),
        ]:
            report, program, expected = self.runs[tag]
            self.assertEqual(reproduce(program, self.inputs), expected, tag)
            self.assertEqual(
                tuple(
                    sum(
                        a[i] != b[i]
                        for a, b in zip(self.expected, expected, strict=True)
                    )
                    for i in range(3)
                ),
                counts,
                tag,
            )
            changes = compare(self.program, program)["units"]
            self.assertEqual(
                {e["entry"] for e in changes if e["status"] == "direct"},
                {e for e, n in zip(ENTRIES, counts, strict=True) if n},
            )
            self.assertEqual(len(report["functions"]["sites"]), 4)

    def test_entry_scoped_model_and_units(self):
        raw = self.request(self.report, None)
        self.assertTrue(all(not c["allow_title"] for c in raw.values()))
        by_entry = self.request(self.report, self.inputs)
        self.assertTrue(all(c["allow_title"] for c in by_entry.values()))
        self.assertEqual(
            by_entry[LINE]["entry_evidence"]["checked_fields"], ["电压等级"]
        )
        self.assertIn(
            "标识[0]、冒号、名称[1]",
            by_entry[STATION]["entry_evidence"]["helper_results"][0]["formula"],
        )
        self.assertEqual(
            by_entry[LOAD]["synthetic_pipelines"][0]["conversion"]["output"], "MW"
        )
        scale = self.request(self.runs["scale"][0], self.inputs)[LOAD]
        self.assertFalse(scale["allow_title"])
        self.assertEqual(scale["synthetic_pipelines"][0]["gap"], "unverified_scale")
        self.assertIsNone(scale["synthetic_pipelines"][0]["conversion"]["output"])
        self.assertEqual(
            self.request(self.runs["max"][0], self.inputs)[LOAD]["synthetic_pipelines"][
                0
            ]["conversion"]["reducer"],
            "max",
        )
        wrong = deepcopy(self.inputs)
        field = next(m for m in wrong["dictionary"]["metrics"] if m["key"] == "loads")
        field["unit"] = "MW"
        with self.assertRaisesRegex(ValueError, "unit or quantity"):
            metrics.verify(self.report, self.catalog, wrong)
        other = deepcopy(self.inputs)
        source = next(s for s in other["rows"]["sources"] if s["key"] == "stations")
        source["columns"].reverse()
        with self.assertRaisesRegex(ValueError, "contract mismatch"):
            metrics.verify(self.report, self.catalog, other)

    def test_unsupported_function_bodies_discarded_results_and_unknown_targets(self):
        for i, (entry, old, new, states) in enumerate(
            [
                (
                    STATION,
                    'r[0] + ":" + r[1]',
                    'r[0] + "do-not-disclose" + r[1]',
                    {"bound_only"},
                ),
                (
                    LINE,
                    ".filter(r -> Integer",
                    ".limit(1).filter(r -> Integer",
                    {"bound_only"},
                ),
                (LINE, ".map(r -> r[0])", ".map(r -> r[0].trim())", {"bound_only"}),
                (
                    LINE,
                    ".map(r -> r[0])",
                    ".map(r -> r[0]).map(String::trim)",
                    {"bound_only", "unsupported"},
                ),
                (LOAD, "Double::sum", "(a, b) -> a - b", {"unsupported"}),
                (
                    STATION,
                    "return repo.stations().stream()",
                    "String ignored = repo.stations().stream()",
                    {"bound_only"},
                ),
            ]
        ):
            folder = self.root / ("negative" + str(i))
            if new.startswith("String ignored"):
                old = next(
                    line.strip()
                    for line in (ROOT / "source/Analysis.java").read_text().splitlines()
                    if old in line
                )
                new = old.replace("return ", "String ignored = ") + ' return "";'
            report, program = scan(
                folder, jars(folder, ("service", old, new)), functions=True
            )
            self.assertNotIn(
                b"do-not-disclose", (folder / "functions.json").read_bytes()
            )
            affected = [s for s in report["functions"]["sites"] if s["caller"] == entry]
            self.assertEqual({s["status"] for s in affected}, states)
            self.assertEqual(
                len([g for g in report["gaps"] if g.get("caller") == entry]),
                len(affected),
            )
            self.assertFalse(self.request(report, self.inputs)[entry]["allow_title"])
            checked = metrics.verify(report, self.catalog, self.inputs)
            self.assertNotIn(entry, {g["method"] for g in checked["pipelines"]})
            self.assertFalse(program["executable"])

    def test_rehashed_invalid_evidence(self):
        def forge(fn):
            content = deepcopy(self.payload)
            fn(content["functions"])
            envelope = encode(
                dict(payload=content, sha256=sha256(encode(content)).hexdigest())
            )
            with self.assertRaises(ValueError):
                unpack(envelope)

        def edit_link(**values):
            forge(lambda f: f["sites"][1].update(**values))

        edit_link(pool=True)
        edit_link(bootstrap=-1)
        edit_link(offset=23)
        edit_link(actual="(I)I")
        edit_link(factory="()Ljava/util/function/Predicate;")
        edit_link(erased="(Ljava/lang/Object;)Ljava/lang/String;")
        edit_link(target="java/lang/Double.sum:(DD)D")
        edit_link(raw="forbidden")
        forge(lambda f: f["sites"].pop())
        forge(lambda f: f["patterns"][LINE]["steps"][0].update(captures=[True]))
        forge(lambda f: f["patterns"][LINE]["steps"][1].update(link=13))
        forge(lambda f: f["patterns"][STATION].update(symbol="private"))
        forge(lambda f: f["patterns"][LOAD].update(scale=54))
        forge(lambda f: f["patterns"][LOAD].update(key=1))
        forge(lambda f: f["patterns"][LOAD].update(merge=65))
        for values in (
            dict(consumer=28),
            dict(captures=[False]),
            dict(target="a.b:(I)V"),
        ):
            report = deepcopy(self.report)
            report["functions"]["sites"][0].update(**values)
            with self.assertRaises(ValueError):
                derive(report)

    def test_bad_classfile_and_old_scan_coverage(self):
        folder = self.root / "legacy"
        paths = jars(folder)
        with ZipFile(paths["service"]) as archive:
            data = archive.read("goas/Analysis.class")
        for bad in (data[:-1], data[:28], bytes(4) + data[4:], data + b"extra"):
            with self.assertRaises(ValueError):
                bs.ClassFile(bad)
        original = bs.ClassFile(data)
        with self.assertRaises(ValueError):
            original.binding(
                LINE,
                13,
                "#52, 0 // InvokeDynamic #2:test:(I)Ljava/util/function/Predicate;",
            )
        report, other = scan(folder, paths)
        self.assertEqual(len(report["gaps"]), 4)
        with self.assertRaisesRegex(ValueError, "incomparable"):
            compare(other, self.program)

    def test_graph_and_receipts_do_not_grant_authority(self):
        report = self.report
        audit = offline_audit(report, self.catalog, self.inputs, grounded=True)
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            self.assertEqual(
                save(
                    report,
                    directory,
                    "sample",
                    audit=audit,
                    catalog=self.catalog,
                    entries=list(ENTRIES),
                    transfer=(self.package.read_bytes(), report["package_sha256"]),
                )["inserted"],
                3,
            )
            drafts = Drafts(directory)
            before = drafts.list()
            check = metrics.verify(report, self.catalog, self.inputs)
            metrics.install(directory, check)
            trials = compare_cases(report, self.program, "sample", self.expected)
            self.assertEqual(install(directory, "sample", report, trials), 3)
            self.assertEqual(install(directory, "sample", report, trials), 0)
            self.assertEqual(drafts.list(), before)
            reader = GraphReader(drafts)
            for code in (
                "GOAS.STATION_ID",
                "GOAS.STATION_NAME",
                "GOAS.VOLTAGE",
                "GOAS.REGION_ID",
                "GOAS.LOAD_KW",
            ):
                self.assertEqual(
                    reader.read(dict(scope="draft", kind="unit", query=code))[
                        "matches"
                    ]["total"],
                    1,
                )
            edges = [e for e in reader.graph["edges"] if e.get("catalog_basis")]
            self.assertEqual(len(edges), 3)
            self.assertNotIn(
                "有功潮流", [f for e in edges for f in e["catalog_fields"]]
            )
            for row in before:
                draft = drafts.get(row["id"])
                view = drafts.expressions(draft)
                self.assertEqual(len(view["derived"]["pipeline"]["reads"]), 2)
                checks = view["review"]["checks"]
                self.assertFalse(checks["complete"] or checks["executable"])
                by_key = {c["key"]: c for c in checks["records"]}
                self.assertEqual(by_key["function_links"]["status"], "pass")
                self.assertEqual(by_key["synthetic_trial"]["counts"]["matched"], 12)
                self.assertEqual(by_key["business_approval"]["status"], "unknown")
                if view["entry"] == LOAD:
                    self.assertEqual(by_key["unit_conversion"]["status"], "pass")
                if view["entry"] == LINE:
                    self.assertIn("电压等级", view["trees"][1]["formula"])
                knowledge = draft["document"]["knowledge"]
                knowledge["evidence"] = [
                    e for e in knowledge["evidence"] if e["project"] != "AKG-Catalog"
                ]
                no_catalog = drafts.expressions(draft)
                self.assertNotIn("pipeline", no_catalog["derived"])
                self.assertTrue(no_catalog["derived"]["functions"])
