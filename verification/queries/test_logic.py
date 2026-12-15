"""Every assertion concerns synthetic execution or static coverage, never production."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from analyzer.logic import derive
from workbench.impact import compare
from workbench.recovery import knowledge

from .fixture import BUILD, VARIANTS, build, scan, versions


def verified(key):
    payload = (BUILD / key / "transfer.json").read_bytes()
    return derive(versions()[key], payload, sha256(payload).hexdigest())


def make(edits):
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        build(directory, edits)
        return scan(directory)


def by_method(change):
    return {u["entry"].split(".")[1].split(":")[0]: u for u in change["units"]}


class LogicTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.logic = {v: verified(v) for v in versions()}
        cls.base = cls.logic["base"]

    def test_local_changes_and_consumed_results(self):
        for key, owner, unaffected, kind in (
            ("exclusive", "a", "b", "access"),
            ("swap", "b", "a", "access"),
            ("return", "a", "b", "repair"),
        ):
            with self.subTest(key=key):
                result = compare(self.base, self.logic[key])
                self.assertFalse(result["executable"])
                self.assertEqual(set(result["source_checks"].values()), {"replayed"})
                seen = by_method(result)
                self.assertEqual(
                    {k for k, v in seen.items() if v["recheck"]}, {owner, "c"}
                )
                self.assertEqual(seen[owner]["status"], "direct")
                self.assertEqual(seen[unaffected]["status"], "evidence_only")
                self.assertEqual(seen["c"]["status"], "affected")
                self.assertFalse(seen["c"]["changes"])
                (impact,) = seen["c"]["affected_by"]
                (edge,) = impact["path"]
                self.assertFalse(impact["tentative"])
                self.assertEqual(edge["producer"], seen[owner]["entry"])
                self.assertEqual(edge["consumer"], seen["c"]["entry"])
                self.assertTrue(edge["before"] and edge["after"])
                delta = next(d for d in seen[owner]["changes"] if d["kind"] == kind)
                self.assertEqual(delta["before"]["id"], delta["after"]["id"])
                self.assertNotEqual(delta["before"]["value"], delta["after"]["value"])
                if key == "exclusive":
                    self.assertIn("start_day ≤ 参数 0", delta["before"]["text"])
                    self.assertIn("start_day < 参数 0", delta["after"]["text"])
                    self.assertNotEqual(
                        delta["before"]["origin"]["class_sha256"],
                        delta["after"]["origin"]["class_sha256"],
                    )
        self.assertTrue(
            all(
                i["status"] == "same_observation"
                for i in compare(self.base, self.base)["units"]
            )
        )

    def test_cards_are_projection_only_and_all_rules_locatable(self):
        for result in self.logic.values():
            self.assertEqual(result["source_check"], "replayed")
            for unit in result["units"]:
                ir, card = unit["logic"], unit["card"]
                self.assertEqual(card, knowledge(ir))
                self.assertFalse(card["executable"] or ir["executable"])
                self.assertIsNone(ir["scope"]["authorization"])
                self.assertIn("business_approval", card["blockers"])
                self.assertEqual(
                    len({c["id"] for c in ir["clauses"]}), len(card["rules"])
                )
                for clause in card["rules"]:
                    ref = clause["source"]
                    origin = ir["origins"][ref["method"]]
                    self.assertEqual(len(origin["jar_sha256"]), 64)
                    self.assertEqual(len(origin["class_sha256"]), 64)
                    self.assertIs(type(ref["offset"]), int)
        a, b, c = [u["logic"] for u in self.base["units"]]
        self.assertEqual(a["parameters"], ["I", "Ljava/lang/String;"])
        self.assertEqual(sum(d["kind"] == "repair" for d in a["clauses"]), 2)
        self.assertFalse(any(d["kind"] == "access" for d in c["clauses"]))
        self.assertEqual(
            {d["entry"] for d in c["dependencies"]}, {a["entry"], b["entry"]}
        )

    def test_uncovered_paths_have_no_implicit_equivalence(self):
        unavailable = make([("W", "stock_plan WHERE", "not_listed WHERE")])
        partial = derive(unavailable)
        self.assertEqual(partial["source_check"], "report_only")
        for left in (self.base, partial):
            result = by_method(compare(left, partial))
            self.assertEqual(result["a"]["status"], "unassessed")
            self.assertEqual(result["c"]["status"], "possible_impact")
            self.assertTrue(result["c"]["affected_by"][0]["tentative"])
        self.assertFalse(partial["units"][0]["logic"]["executable"])

    def test_replay_detects_valid_looking_tampering_and_policy_drift(self):
        report = deepcopy(versions()["base"])
        payload = (BUILD / "base/transfer.json").read_bytes()
        checksum = sha256(payload).hexdigest()
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            derive(report, payload, "0" * 64)
        with self.assertRaisesRegex(ValueError, "supply both"):
            derive(report, payload)
        report["units"][0]["query_paths"][0]["predicates"][1]["op"] = "lt"
        with self.assertRaisesRegex(ValueError, "differs"):
            derive(report, payload, checksum)
        report["units"][0]["query_paths"][0]["predicates"][1]["parameter"] = False
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            derive(report)
        other = deepcopy(self.base)
        other["scope"]["policy"] = "e" * 64
        with self.assertRaisesRegex(ValueError, "incomparable"):
            compare(self.base, other)
        report = deepcopy(versions()["base"])
        report["executable"] = True
        with self.assertRaises(ValueError):
            derive(report)

    def test_renumbered_sites_do_not_change_rules(self):
        extra = [
            (
                "U",
                "public int a(",
                "private int unused(int d, String s) { return a(d,s); } public int a(",
            )
        ]
        result = make(extra)
        self.assertNotEqual(result["calls"], versions()["base"]["calls"])
        diff = compare(self.base, derive(result))
        self.assertTrue(
            all(item["status"] == "evidence_only" for item in diff["units"])
        )

    def test_two_hops_and_discarded_values(self):
        extra = [
            (
                "U",
                "public void emit(",
                """public int d(String s,int n,int m) { return c(s,n,m)+1; }
                public int e(String s,int n,int m) { a(m,s); return b(m,n,s); }
                public void emit(""",
            ),
            (
                "U",
                "System.out.println(c(s, n, m));",
                """System.out.println(c(s, n, m));
                System.out.println(d(s, n, m)); System.out.println(e(s, n, m));""",
            ),
        ]
        left, right = [
            derive(make(extra + VARIANTS[key])) for key in ("base", "exclusive")
        ]
        diff = by_method(compare(left, right))
        self.assertEqual(diff["d"]["status"], "affected")
        route = diff["d"]["affected_by"][0]["path"]
        self.assertEqual(len(route), 2)
        self.assertEqual(route[0]["consumer"], diff["c"]["entry"])
        self.assertEqual(route[1]["consumer"], diff["d"]["entry"])
        self.assertTrue(diff["e"]["affected_by"][0]["tentative"])
        self.assertNotEqual(diff["e"]["status"], "affected")

    def test_ir_behavior_and_detects_wrong_direction(self):
        from .behavior import CASES, ir_outputs
        from .fixture import run
        from .trials import compare_cases
        from workbench.claims import trial_counts

        for name, program in self.logic.items():
            self.assertEqual(ir_outputs(program), run(BUILD / name, CASES))
        # Keep the query sources and numeric inputs intact, only swap the operands.
        counterexample = deepcopy(self.base)
        ir = counterexample["units"][2]["logic"]
        expression = next(c["value"] for c in ir["clauses"] if c["kind"] == "return")
        expression["children"][0]["children"].reverse()
        expected = run(BUILD / "base", CASES)
        wrong = ir_outputs(counterexample)
        self.assertEqual(expected[1][2], -48)
        self.assertEqual(wrong[1][2], 48)
        trials = compare_cases(self.base, "test", expected, wrong)
        self.assertEqual(
            [
                trial_counts(u["logic"], t)["different"]
                for u, t in zip(self.base["units"], trials, strict=True)
            ],
            [0, 0, 12],
        )
        denied = deepcopy(trials[2])
        denied["cases"].append(denied["cases"][0])
        self.assertIsNone(trial_counts(ir, denied))

    def test_separate_verification_layers_and_namespace_isolation(self):
        from analyzer.store import save
        from workbench.drafts import Drafts
        from workbench.claims import assessment
        from workbench.scan import view_for
        from verification.goas.evaluation.lineage import offline_audit
        from .fixture import CATALOG, run
        from .behavior import CASES, ir_outputs
        from .trials import compare_cases, install

        report = versions()["base"]
        expected = run(BUILD / "base", CASES)
        receipts = compare_cases(self.base, "alpha", expected, ir_outputs(self.base))
        for u in self.base["units"]:
            checks = u["checks"]
            self.assertFalse(checks["complete"] or checks["executable"])
            by_key = {r["key"]: r for r in checks["records"]}
            self.assertEqual(by_key["replay"]["status"], "pass")
            self.assertEqual(by_key["query_labels"]["status"], "unknown")
            self.assertEqual(by_key["synthetic_trial"]["status"], "unknown")
            self.assertEqual(by_key["business_approval"]["status"], "unknown")
            self.assertEqual(sum(checks["counts"].values()), len(checks["records"]))
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            db = Drafts(directory)
            for ns in ("alpha", "beta"):
                save(
                    report,
                    directory,
                    ns,
                    audit=offline_audit(report, CATALOG, grounded=True),
                    catalog=CATALOG,
                )
            initial = db.list()
            bad = deepcopy(receipts)
            bad[-1]["entry"] = bad[0]["entry"]
            with self.assertRaisesRegex(ValueError, "no matching"):
                install(directory, "alpha", report, bad)
            self.assertEqual(install(directory, "alpha", report, receipts), 3)
            self.assertEqual(install(directory, "alpha", report, receipts), 0)
            self.assertEqual(db.list(), initial)
            for row in db.list():
                draft = db.get(row["id"])
                page = db.expressions(draft)["review"]
                statuses = {r["key"]: r for r in page["checks"]["records"]}
                self.assertEqual(statuses["query_labels"]["status"], "pass")
                self.assertTrue(
                    all(
                        r["status"] == "unknown"
                        for r in statuses.values()
                        if r["layer"] == "production"
                    )
                )
                check = statuses["synthetic_trial"]
                bound = row["unit"].startswith("alpha-")
                self.assertEqual(check["status"], "pass" if bound else "unknown")
                if bound:
                    self.assertEqual(check["counts"]["matched"], 12)
                self.assertEqual(
                    page["card"]["observed"], page["checks"]["scope"]["observed"]
                )
            with db.connect() as conn:
                conn.execute(
                    "UPDATE synthetic_trials SET revision=? WHERE draft=?",
                    ("e" * 64, receipts[0]["draft"]),
                )
            view = db.expressions(db.get(receipts[0]["draft"]))
            self.assertEqual(
                next(
                    r
                    for r in view["review"]["checks"]["records"]
                    if r["key"] == "synthetic_trial"
                )["status"],
                "unknown",
            )
        unit = report["units"][0]
        ir = self.base["units"][0]["logic"]
        view = view_for(report, unit, ir["report"], {}, dict(evidence=[]))
        fail = deepcopy(receipts[0])
        fail["cases"][0]["actual"] = "d" * 64
        result = assessment(ir, view, trial=fail)
        self.assertEqual(result["counts"]["fail"], 1)
        self.assertFalse(result["complete"])
        for kind, state in [
            ("unsupported", "unsupported"),
            ("query_budget", "truncated"),
            ("opaque_string", "unknown"),
        ]:
            incomplete = deepcopy(ir)
            incomplete["gaps"] = [dict(kind=kind, method=unit["entry"], offset=0)]
            records = assessment(incomplete, view)["records"]
            self.assertEqual(
                next(item["status"] for item in records if item["key"] == "coverage"),
                state,
            )
