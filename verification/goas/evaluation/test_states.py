"""Static recovery, replay and counterexamples using only synthetic application JARs."""

from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from analyzer import contextual as ctx, grounding, metrics, name_scope, semantic, states
from analyzer.field import encode
from analyzer.logic import derive
from analyzer.receive import unpack
from analyzer.store import save
from verification.synthetic_trials import install
from workbench.drafts import Drafts
from workbench.explore import GraphReader
from workbench.expressions import visible_return
from workbench.impact import compare
from . import lineage
from .returns import FIXTURE, HEAVY, MARGIN, RISK
from .sets import jars, scan
from .state_eval import STATUS, ENTRIES, VARIANTS, reference, reproduce
from .state_inputs import contracts, codes
from .state_trials import compare_cases, input_keys, distinct
from .verify import ROOT


class StateTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.catalog, cls.inputs = contracts()
        cls.runs = {}
        for key, edit in VARIANTS.items():
            folder = cls.root / key
            paths = jars(folder, edit)
            report, program = scan(folder, paths, codes=codes())
            cls.runs[key] = (report, program, reference(folder, paths))
        cls.report, cls.program, cls.base = cls.runs["base"]
        cls.package = cls.root / "base/states.json"
        cls.payload = json.loads(cls.package.read_text())["payload"]

    def request(self, report, inputs):
        data = semantic.contextual_data(report, "", True)
        metrics.attach(report, self.catalog, inputs, data)
        grounding.prepare(report, data, self.catalog, inputs)
        req = ctx.context_for(
            data,
            ctx.paths(report),
            list(range(len(report["units"]))),
            ctx.project_catalog(self.catalog),
            {},
            {},
        )
        self.assertNotIn("goas/", json.dumps(req))
        return {report["units"][c["id"]]["entry"]: c for c in req["candidates"]}

    def test_all_six_returns_and_impact(self):
        self.assertEqual(len(self.base), 64)
        keys = input_keys(self.program, self.inputs)
        self.assertEqual(keys[STATUS], ["units"])
        self.assertEqual(
            keys[RISK], ["backup", "energy", "limit", "lines", "members", "ratings"]
        )
        self.assertEqual(
            [
                len(distinct(keys[k], i, self.base, self.base))
                for i, k in enumerate(ENTRIES)
            ],
            [20, 10, 9, 16, 9, 45],
        )
        with self.assertRaisesRegex(ValueError, "unaccounted"):
            distinct(["units"], 5, self.base, self.base)
        for key, diff in zip(VARIANTS, (0, 17, 15, 3, 10, 4, 10, 7), strict=True):
            with self.subTest(key=key):
                report, program, out = self.runs[key]
                self.assertEqual(len(report["calls"]), 44)
                self.assertEqual(reproduce(program, self.inputs), out)
                changed = RISK if key in ("bound", "priority", "signal") else STATUS
                for i, k in enumerate(ENTRIES):
                    cases = distinct(keys[k], i, self.base, out)
                    self.assertEqual(
                        sum(a != b for _, a, b in cases), diff if k == changed else 0
                    )
                changes = compare(self.program, program)["units"]
                self.assertEqual(
                    [u["entry"] for u in changes if u["status"] == "direct"],
                    [changed] if diff else [],
                )
                self.assertFalse(program["executable"])

    def test_short_circuit_last_write_and_signed_boundary(self):
        self.assertEqual(
            [out[0] for out in self.base[5:11]],
            [
                "{G=UNKNOWN}",
                "<number>",
                "{G=UNKNOWN}",
                "{G=UNKNOWN}",
                "<index>",
                "<index>",
            ],
        )
        self.assertEqual(
            [out[0] for out in self.base[13:16]], ["{G=STOP}", "{G=RUN}", "{G=UNKNOWN}"]
        )
        cases = [
            dict(FIXTURE, lines=f"L,110,{v}", ratings="L,100", members="L,1")
            for v in (89, -89, 90, -90)
        ]
        folder = self.root / "threshold-edges"
        expected = reference(folder, jars(folder), cases)
        self.assertEqual([r[1] for r in expected], ["[]", "[]", "[L]", "[L]"])
        self.assertEqual(reproduce(self.program, self.inputs, cases), expected)

    def test_package_without_literal_text_or_target_classes(self):
        content = self.package.read_bytes()
        self.assertEqual(self.payload["schema"], "akg.field/7")
        for code in codes():
            self.assertNotIn(encode(code), content)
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
        for bad in (["A", "A"], ["中文"], ["x y"], [None], [""], ["X" * 33]):
            with self.assertRaises(ValueError):
                states.book(bad)

    def test_missing_and_partial_permission(self):
        for i, allowed in enumerate(([], ["RUN", "AMBER"])):
            folder = self.root / ("limited" + str(i))
            report, program = scan(folder, jars(folder), codes=allowed)
            inputs = deepcopy(self.inputs)
            inputs["dictionary"]["state_codes"] = allowed
            with self.assertRaisesRegex(ValueError, "state code list"):
                metrics.verify(report, self.catalog, self.inputs)
            request = self.request(report, inputs)
            for k in (STATUS, RISK):
                self.assertFalse(request[k]["allow_title"])
                for code in set(codes()) - set(allowed):
                    self.assertNotIn(json.dumps(code), json.dumps(request[k]))
            with self.assertRaises(ValueError):
                reproduce(program, inputs)
        obj = dict(
            op="state_code", offset=3, value=0, book="a" * 64, code_label="discard"
        )
        self.assertNotIn("code_label", visible_return(obj, [], [], []))
        wrong = deepcopy(self.inputs)
        wrong["dictionary"]["state_codes"].reverse()
        with self.assertRaisesRegex(ValueError, "state code list"):
            metrics.verify(self.report, self.catalog, wrong)
        wrong = deepcopy(self.inputs)
        next(r for r in wrong["dictionary"]["metrics"] if r["key"] == "units")[
            "unit"
        ] = "kW"
        with self.assertRaises(ValueError):
            metrics.verify(self.report, self.catalog, wrong)
        for k in (STATUS, RISK):
            self.assertFalse(self.request(self.report, None)[k]["allow_title"])

    def test_unrecognized_writes_and_string_receivers(self):
        for i, (old, new) in enumerate(
            [
                ("result.put(r[0]", "result.putIfAbsent(r[0]"),
                ('"ok".equals(r[2])', 'r[2].equals("ok")'),
                ("result.put(r[0]", "result.put(r[0].trim()"),
            ]
        ):
            folder = self.root / ("negative" + str(i))
            report, program = scan(
                folder, jars(folder, ("service", old, new)), codes=codes()
            )
            self.assertIn("gap", report["returns"][STATUS])
            self.assertFalse(self.request(report, self.inputs)[STATUS]["allow_title"])
            self.assertFalse(program["executable"])
            affected = next(
                u
                for u in compare(self.program, program)["units"]
                if u["entry"] == STATUS
            )
            self.assertEqual(affected["status"], "unassessed")

    def test_tampering_even_with_recomputed_checksum(self):
        for alter in [
            lambda s: s["book"].update(size=1),
            lambda s: s["maps"][STATUS].update(key=True),
            lambda s: s["maps"][STATUS].update(put=78),
            lambda s: s["maps"][STATUS].update(label="literal"),
            lambda s: s["maps"][STATUS]["cases"][0].update(column=0),
            lambda s: s["maps"][STATUS]["cases"][0].update(test="ne"),
            lambda s: s["maps"][STATUS]["cases"][1].update(limit=1),
            lambda s: s["maps"][STATUS]["cases"][0].update(target=63),
            lambda s: s["maps"][STATUS]["fallback"].update(index=False),
            lambda s: next(iter(s["helpers"].values()))[0].update(offset=999),
        ]:
            data = deepcopy(self.payload)
            alter(data["states"])
            with self.assertRaises(ValueError):
                unpack(
                    encode(dict(payload=data, sha256=sha256(encode(data)).hexdigest()))
                )
        report = deepcopy(self.report)
        report["states"]["book"]["revision"] = "0" * 64
        with self.assertRaises(ValueError):
            derive(report)

    def test_local_evidence_and_scope_conflicts(self):
        req = self.request(self.report, self.inputs)
        row = req[STATUS]
        self.assertTrue(row["allow_title"])
        self.assertEqual(
            {r["role"] for r in row["synthetic_pipelines"][0]["reads"]},
            {"group_key", "text_condition", "numeric_condition"},
        )
        args = req[RISK]["entry_evidence"]["state_arguments"]
        self.assertEqual([a["parameter"] for a in args], [0, 1, 2])
        self.assertEqual(
            [a["sources"][0]["candidate"] for a in args],
            [req[k]["id"] for k in (MARGIN, HEAVY, ENTRIES[4])],
        )
        for entry, title, reason in (
            (STATUS, "按标识汇总状态", "aggregation"),
            (STATUS, "逐台登记状态", None),
            (HEAVY, "线路接近限额筛选", "proximity"),
            (HEAVY, "超过九成的线路", "quantitative"),
            (HEAVY, "９０％以上的线路", "quantitative"),
            (HEAVY, "按阈值筛选线路", None),
            (MARGIN, "线路运行裕度", "member_scope"),
            (MARGIN, "计算限额与汇总潮流的差值", None),
        ):
            scope = req[entry]["result_scope"]
            self.assertEqual(name_scope.conflict(scope, dict(title=title)), reason)
            self.assertEqual(
                name_scope.conflict(scope, dict(title=title, catalog_refs=[])),
                "citations",
            )

    def test_bounded_format_retry_and_replay(self):
        original = lineage.abstain

        def run(change):
            calls = []

            def respond(request):
                self.assertNotIn("private-rejection", json.dumps(request))
                calls.append("output_correction" in request)
                answer = original(request)
                change(answer["items"][0], len(calls))
                return answer

            with patch.object(lineage, "abstain", respond):
                result = lineage.offline_audit(
                    self.report, self.catalog, self.inputs, grounded=True
                )
            return result, calls

        audit, calls = run(
            lambda item, n: item.update(extra="private-rejection") if n == 1 else None
        )
        self.assertEqual(calls.count(True), 1)
        semantic.annotations(self.report, audit, self.catalog)
        action = audit["stages"][0]["format_retries"][0]
        self.assertFalse(action["review"])
        self.assertEqual(
            action["rejected"]["items"][0].pop("extra"), "private-rejection"
        )
        audit["request_sha256"] = ctx.digest(audit["stages"])
        with self.assertRaisesRegex(ValueError, "unwarranted"):
            semantic.annotations(self.report, audit, self.catalog)
        with self.assertRaises(ctx.ResponseShapeError):
            run(lambda item, n: item.update(extra="private-rejection"))
        for bad in (dict(id=True), dict(catalog_refs=["unknown"])):
            with self.assertRaises(ValueError):
                run(lambda item, n: item.update(bad) if n == 1 else None)

    def test_scoped_graph_receipts_and_conflict_withholding(self):
        original = lineage.abstain

        def answer(request):
            stub = original(request)
            for row in stub["items"]:
                entry = self.report["units"][row["id"]]["entry"]
                if entry == HEAVY:
                    row.update(
                        decision="suggest",
                        title="线路接近限额筛选",
                        catalog_refs=["line", "rating"],
                    )
                if entry == STATUS:
                    row.update(
                        decision="suggest",
                        title="逐台登记状态",
                        catalog_refs=["generator"],
                    )
            return stub

        with patch.object(lineage, "abstain", answer):
            audit = lineage.offline_audit(
                self.report, self.catalog, self.inputs, grounded=True
            )
        notes, details = semantic.annotations(self.report, audit, self.catalog)
        self.assertNotIn(HEAVY, notes["notes"])
        self.assertEqual(details[HEAVY]["decision"], "abstain")
        self.assertEqual(details[HEAVY]["title_check"]["reason"], "proximity")
        ids = {u["entry"]: i for i, u in enumerate(self.report["units"])}
        self.assertNotIn(ids[HEAVY], audit["items"][ids[RISK]]["unit_refs"])
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            result = save(
                self.report,
                d,
                "sample",
                audit=audit,
                catalog=self.catalog,
                entries=[STATUS, RISK],
                transfer=(self.package.read_bytes(), self.report["package_sha256"]),
            )
            self.assertEqual(result["inserted"], 6)
            db = Drafts(d)
            old = db.list()

            def views():
                return {
                    v["entry"]: v
                    for row in old
                    if (v := db.expressions(db.get(row["id"])))
                }

            for k in (STATUS, RISK):
                self.assertFalse(views()[k]["derived"]["state_decisions"]["complete"])
            metrics.install(d, metrics.verify(self.report, self.catalog, self.inputs))
            trials = compare_cases(self.report, self.program, "sample", self.base)
            self.assertEqual(install(d, "sample", self.report, trials), 6)
            self.assertEqual(install(d, "sample", self.report, trials), 0)
            self.assertEqual(db.list(), old)
            results = views()
            self.assertEqual(set(results), set(ENTRIES))
            for k, num in zip(ENTRIES, [20, 10, 9, 16, 9, 45], strict=True):
                view = results[k]
                checks = view["review"]["checks"]
                self.assertFalse(checks["complete"] or checks["executable"])
                info = {r["key"]: r for r in checks["records"]}
                self.assertEqual(info["synthetic_trial"]["counts"]["matched"], num)
                self.assertEqual(info["business_approval"]["status"], "unknown")
                if k in (STATUS, RISK):
                    self.assertTrue(view["derived"]["state_decisions"]["complete"])
                    self.assertEqual(info["state_codes"]["status"], "pass")
                if k in (STATUS, HEAVY, MARGIN):
                    self.assertEqual(
                        info["operation_title"]["status"],
                        {STATUS: "pass", HEAVY: "fail", MARGIN: "unknown"}[k],
                    )
            reader = GraphReader(db)
            reader.read(dict(scope="draft"))
            self.assertEqual(
                len(
                    [e for e in reader.graph["edges"] if e["relation"] == "returns_to"]
                ),
                4,
            )
            for code in (
                "GOAS.GENERATOR_ID",
                "GOAS.GENERATOR_MW",
                "GOAS.GENERATOR_QUALITY",
            ):
                self.assertEqual(
                    reader.read(dict(scope="draft", kind="unit", query=code))[
                        "matches"
                    ]["total"],
                    1,
                )
