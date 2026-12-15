"""Isolated catalog review beside three synthetic pipelines. No live data or model."""

from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from akg.knowledge import digest
from analyzer import compare_catalog, metrics
from analyzer.store import save
from workbench.drafts import Drafts
from workbench.explore import GraphReader
from .function_inputs import contracts
from .functions import ENTRIES
from .lineage import offline_audit
from .sets import jars, scan


def fixture():
    def obj(code, label, columns):
        return dict(
            id=code,
            label=label,
            ref=digest(code),
            columns=[
                dict(
                    label=name,
                    type="integer" if ref == "code" else "text",
                    primary=pk,
                    reference=ref,
                    ref=digest([code, i]),
                )
                for i, (name, pk, ref) in enumerate(columns)
            ],
        )

    return dict(
        schema="akg.catalog-projection/1",
        provider="fixture",
        origin="synthetic",
        source=digest("offline"),
        contract=digest("contract"),
        snapshot=digest("v1"),
        objects=[
            obj(
                "station",
                "演练厂站",
                [("厂站ID", True, "none"), ("名称", False, "none")],
            ),
            obj(
                "wire",
                "演练线路",
                [
                    ("标识", True, "none"),
                    ("电压等级", False, "code"),
                    ("有功潮流", False, "none"),
                ],
            ),
            obj("load", "负荷", [("标识", True, "none")]),
        ],
    )


class ReviewTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog, inputs = contracts()
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            cls.report, _ = scan(root, jars(root), functions=True)
        cls.audit = offline_audit(cls.report, cls.catalog, inputs, grounded=True)
        cls.check = metrics.verify(cls.report, cls.catalog, inputs)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.snapshot = fixture()
        for namespace in ("alpha", "beta"):
            save(
                self.report,
                self.path,
                namespace,
                audit=self.audit,
                catalog=self.catalog,
                entries=list(ENTRIES),
            )
        metrics.install(self.path, self.check)
        self.store = Drafts(self.path)
        self.reader = GraphReader(self.store)

    def key(self, i):
        return digest(["alpha", ENTRIES[i], digest(self.report)])[:32]

    def install(self, previous=None):
        return compare_catalog.install(
            self.path,
            "alpha",
            self.report,
            self.audit,
            self.catalog,
            self.snapshot,
            previous,
        )

    def edges(self):
        self.reader.read({})
        return [
            e
            for e in self.reader.graph["edges"]
            if e.get("catalog_basis") == "compared"
        ]

    def test_fields_are_scoped_and_never_become_confirmed_mappings(self):
        before = self.store.list()
        self.assertEqual(len(self.edges()), 0)
        result = self.install()
        self.assertEqual(result["fields"], dict(candidate=3, code=1, absent=2))
        self.assertFalse(result["executable"])
        self.assertEqual(self.install()["existing"], 3)
        self.assertEqual(self.store.list(), before)
        edges = self.edges()
        self.assertEqual(len(edges), 3)
        self.assertEqual(
            {e["source"] for e in edges},
            {"unit:" + digest(self.key(i)) for i in range(3)},
        )
        self.assertNotIn("有功潮流", [f for e in edges for f in e["catalog_fields"]])
        line = next(e for e in edges if "电压等级" in e["catalog_fields"])

        def hub(column):
            return self.reader.read(
                dict(focus=line["target"], mode="focus", column=column)
            )["hub"]

        view = hub("电压等级")
        self.assertEqual(len(view["catalog_units"]), 1)
        self.assertEqual(view["readers"]["total"] + view["writers"]["total"], 0)
        self.assertFalse(hub("有功潮流")["catalog_units"])
        for i in range(3):
            draft = self.store.get(self.key(i))
            view = self.store.expressions(draft)
            checks = view["review"]["checks"]
            self.assertFalse(checks["executable"] or checks["complete"])
            self.assertEqual(
                [r["status"] for r in checks["records"] if r["layer"] == "production"],
                ["unknown"] * 6,
            )
            self.assertEqual(
                next(r for r in checks["records"] if r["key"] == "catalog_review")[
                    "status"
                ],
                "unknown",
            )
            self.assertNotIn("SECRET", json.dumps(view))
            k = draft["document"]["knowledge"]
            k["evidence"] = [e for e in k["evidence"] if e["project"] != "AKG-LLM"]
            self.assertNotIn("catalog_review", self.store.expressions(draft)["derived"])

    def test_revision_change_is_explicit_and_never_falls_back_on_damage(self):
        first = self.install()["projection"]
        other = deepcopy(self.snapshot["objects"][1])
        other.update(id="second", label="备用线路", ref=digest("second"))
        for col in other["columns"]:
            col["ref"] = digest(["new", col["ref"]])
        self.snapshot["objects"].append(other)
        self.snapshot["snapshot"] = digest("next")
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.install()
        self.assertEqual(len(self.edges()), 3)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.install("a" * 64)
        result = self.install(first)
        self.assertEqual(result["groups"], {"candidate": 2, "ambiguous": 1})
        self.assertEqual(len(self.edges()), 2)
        with closing(self.store.connect()) as db, db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM catalog_reviews").fetchone()[0], 6
            )
            db.execute(
                "UPDATE catalog_projections SET payload='{}' WHERE revision=?",
                (result["projection"],),
            )
        self.assertFalse(self.edges())
        self.assertNotIn(
            "catalog_review",
            self.store.expressions(self.store.get(self.key(0)))["derived"],
        )
        with self.assertRaisesRegex(ValueError, "corrupt"):
            self.install()

    def test_tool_change_revokes_only_bound_evidence(self):
        self.install()
        draft = self.store.get(self.key(1))
        tool = draft["document"]["logic_ir"]["tools"][0]
        tool["lineage"]["jar_sha256"] = digest("new")
        tool["revision"] = digest(tool["lineage"])
        self.store.save({k: draft[k] for k in ("id", "revision", "document")})
        self.assertIsNone(self.store.expressions(self.store.get(self.key(1))))
        self.assertEqual(len(self.edges()), 2)
        with self.assertRaisesRegex(ValueError, "tool revision"):
            self.install()

    def test_replaced_dictionary_invalidates_evidence(self):
        self.install()
        self.assertEqual(len(self.edges()), 3)
        with closing(self.store.connect()) as db, db:
            changed = dict(self.check, dictionary=digest("different"))
            db.execute(
                "UPDATE metric_checks SET revision=?,payload=?",
                (digest(changed), json.dumps(changed)),
            )
        self.assertFalse(self.edges())
        self.assertNotIn(
            "catalog_review",
            self.store.expressions(self.store.get(self.key(2)))["derived"],
        )
        with self.assertRaisesRegex(ValueError, "synthetic check"):
            self.install()
