"""Controlled inference and replay tests with no network, model or stored answers."""

from copy import deepcopy
from unittest import TestCase
from tempfile import TemporaryDirectory
from pathlib import Path
from analyzer.known import export
from workbench.drafts import Drafts
from workbench.expressions import SCHEMA, trees
from analyzer.store import save

from analyzer import contextual as ctx
from analyzer.semantic import contextual_data, validate, annotations, SYSTEM
from hashlib import sha256


def fixture():
    a, b, c, w, port = [
        f"app/A.{key}:()I" for key in ("outer", "middle", "lines", "wrap", "read")
    ]
    calls = [
        dict(caller=src, callee=dst, offset=i)
        for i, (src, dst) in enumerate([(a, b), (b, w), (w, c), (c, port)])
    ]
    return dict(
        schema="akg.discovery/1",
        executable=False,
        gaps=[],
        anchors=[port],
        calls=calls,
        units=[
            dict(
                entry=m,
                evidence_methods=[c],
                possible_implementations={},
                site_ids=list(range(i, 4)),
            )
            for m, i in [(a, 0), (b, 1), (c, 3)]
        ],
        facts={c: [[3, "string_argument", "lines"]]},
    )


CATALOG = {
    "object_types": [
        {
            "object_type": "line",
            "label": "线路",
            "queryable": True,
            "internal": "private",
        },
        {"object_type": "grid", "label": "电网", "queryable": False},
    ]
}


class ContextTests(TestCase):
    def setUp(self):
        self.report = fixture()
        self.report.update(
            artifacts=[dict(name="demo.jar", sha256="f" * 64)],
            classes={"app/A": dict(artifact=0, sha256="0" * 64)},
        )
        for unit in self.report["units"]:
            unit["anchors"] = self.report["anchors"]
        self.catalog = ctx.project_catalog(CATALOG)
        self.data = contextual_data(self.report, "", True)
        self.sent = []

    def simulate(self, request):
        self.sent.append(deepcopy(request))
        return dict(
            items=[
                dict(
                    id=c["id"],
                    title=f"候选{c['id']}",
                    decision="suggest",
                    question="何种对象？",
                    basis="调用记录",
                    unknowns=["单位未知"],
                    site_ids=[c["site_ids"][0]],
                    unit_refs=list(c["required_unit_refs"]),
                    catalog_refs=["line"],
                )
                for c in request["candidates"]
            ]
        )

    def test_order_and_replay(self):
        items, stages = ctx.run(
            self.report, self.data, self.catalog, {}, self.simulate, validate
        )
        self.assertEqual([s["ids"] for s in stages], [[2], [1], [0]])
        self.assertNotIn("private", str(self.sent))
        self.assertNotIn("app/A.lines", str(self.sent))
        self.assertEqual(self.sent[0]["catalog"]["line"]["label"], "线路")
        self.assertEqual(self.sent[2]["candidates"][0]["required_unit_refs"], [1, 2])
        link = self.sent[2]["candidates"][0]["relations"][1]
        self.assertEqual(
            (link["path"], link["title"], link["status"]),
            ([0, 1, 2], "候选2", "hypothesis"),
        )
        audit = dict(
            report=ctx.digest(self.report),
            model="offline",
            profile="0" * 64,
            prompt_sha256=sha256((SYSTEM + ctx.INSTRUCTIONS).encode()).hexdigest(),
            masked=True,
            context_chars=0,
            context_digest=ctx.digest(""),
            request_sha256=ctx.digest(stages),
            stages=stages,
            catalog=ctx.digest(CATALOG),
            prior=None,
            items=items,
        )
        _, details = annotations(self.report, audit, CATALOG)
        self.assertEqual(len(details[self.report["units"][0]["entry"]]["relations"]), 2)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            save(self.report, path, "lab", audit=audit, catalog=CATALOG)
            prior = export(self.report, path, "lab")
            self.assertEqual(len(prior["units"]), 3)
            self.assertEqual(prior["units"][0]["title"], "候选0")
            with self.assertRaises(ValueError):
                export(self.report, path, "other")
            with self.assertRaises(ValueError):
                export(dict(self.report, version=2), path, "lab")
        for changed in (None, {**CATALOG, "revision": 2}):
            with self.assertRaises(ValueError):
                annotations(self.report, audit, changed)
        audit["stages"][-1]["links"][0]["relations"][0]["path"] = [55]
        with self.assertRaises(ValueError):
            annotations(self.report, audit, CATALOG)

    def test_expression_scope_and_storage(self):
        method = self.report["units"][2]["entry"]
        rows = self.report["facts"][method]
        rows.append([116, "scaled_skip", "abs_x*10:lt:y*9:130"])
        data = contextual_data(self.report, "", True)
        ctx.run(self.report, data, self.catalog, {}, self.simulate, validate)
        request = self.sent[0]
        self.assertEqual(request["expression_schema"], SCHEMA)
        self.assertNotIn(method, str(request["expressions"]))
        root = trees(rows)[0]["root"]
        self.assertEqual((root["op"], root["value"]), ("jump_if", "130"))
        a, b = root["children"][0]["children"]
        self.assertEqual([x["children"][1]["value"] for x in (a, b)], ["10", "9"])
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            save(self.report, path, "lab")
            db = Drafts(path)
            draft = db.get(
                next(row["id"] for row in db.list() if "outer" in row["title"])
            )
            view = db.expressions(draft)
            actual = view["trees"][0]
            self.assertEqual(actual["method"], method)
            self.assertEqual(actual["role"], "downstream")
            self.assertEqual(
                actual["root"], next(iter(request["expressions"].values()))[0]["root"]
            )
            draft["document"]["knowledge"]["evidence"][0]["item"] = method
            self.assertIsNone(db.expressions(draft))
            with db.connect() as conn:
                conn.execute("UPDATE discovery_evidence SET report='{}'")
            self.assertIsNone(db.expressions(db.get(draft["id"])))

    def test_expression_controls(self):
        rows = [
            [6, "return_if", "ge:90"],
            [34, "parse_fallback", "index_0:index_1:number_format"],
        ]
        result, fallback = trees(rows)
        self.assertEqual(result["root"]["children"][0]["op"], "ge")
        self.assertEqual(
            [x["children"][0]["value"] for x in fallback["root"]["children"]],
            ["0", "1"],
        )
        self.assertEqual(trees([[1, "jump", "lt:90"], [2, "return_if", "bad"]]), [])

    def test_prior_and_cycle(self):
        prior = dict(
            report=ctx.digest(self.report),
            units=[
                dict(
                    entry=self.report["units"][0]["entry"], revision="v1", title="上层"
                )
            ],
        )
        known = ctx.prior_units(self.report, prior)
        ctx.run(self.report, self.data, self.catalog, known, self.simulate, validate)
        self.assertEqual(
            self.sent[0]["candidates"][0]["relations"][0]["direction"], "called_by"
        )
        self.assertEqual(self.sent[0]["candidates"][0]["required_unit_refs"], [0])
        self.assertNotIn(0, self.sent[-1]["candidates"][0]["required_unit_refs"])
        with self.assertRaises(ValueError):
            ctx.prior_units(self.report, dict(prior, report="stale"))
        self.assertEqual(list(ctx.batches({0: {1: [0]}, 1: {0: [1]}})), [[0, 1]])

    def test_reject_cross_references(self):
        for key, value in (
            ("unit_refs", [99]),
            ("catalog_refs", ["grid"]),
            ("unit_refs", []),
        ):

            def wrong(request):
                response = self.simulate(request)
                if request["candidates"][0]["id"] == 1:
                    response["items"][0][key] = value
                return response

            with self.assertRaises(ValueError):
                ctx.run(self.report, self.data, self.catalog, {}, wrong, validate)
        with self.assertRaises(ValueError):
            ctx.project_catalog({"object_types": []})
