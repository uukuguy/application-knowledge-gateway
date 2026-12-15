"""Synthetic records only. Never call a model, a gateway or a source."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from analyzer.semantic import annotations, request_data, SYSTEM, validate
from analyzer.store import save
from akg.knowledge import digest
from workbench.drafts import Drafts
from hashlib import sha256

ENTRY = "app/App.analyse:()I"
READER = "app/Reader.grid:()I"
ANCHOR = "bus/API.read:()I"
REPORT = dict(
    schema="akg.discovery/1",
    executable=False,
    anchors=[ANCHOR],
    gaps=[],
    classes={"app/Reader": dict(artifact=0, sha256="0" * 64)},
    artifacts=[dict(name="secret.jar", sha256="a" * 64)],
    units=[dict(entry=ENTRY, site_ids=[0, 1], anchors=[ANCHOR])],
    calls=[
        dict(caller=ENTRY, callee=READER, offset=2),
        dict(caller=READER, callee=ANCHOR, offset=7),
    ],
)
ITEM = dict(
    id=0,
    decision="suggest",
    title="查询",
    question="取数含义？",
    basis="调用 read",
    unknowns=["含义"],
    site_ids=[0, 1],
)


def audit(item):
    return dict(
        report=digest(REPORT),
        masked=False,
        context_chars=0,
        model="synthetic",
        profile="0" * 64,
        prompt_sha256=sha256(SYSTEM.encode()).hexdigest(),
        request_sha256=digest(request_data(REPORT)),
        items=[item],
    )


class SemanticTests(TestCase):
    def test_input_is_whitelisted(self):
        report = deepcopy(REPORT)
        report["units"][0]["title"] = "hidden answer"
        report["reference"] = "hidden answer"
        self.assertEqual(request_data(report), request_data(REPORT))
        masked = str(request_data(report, mask=True))
        for text in ("app/", "analyse", "grid", "secret.jar", "hidden answer"):
            self.assertNotIn(text, masked)
        self.assertIn(ANCHOR, masked)

    def test_incomplete_or_unbound(self):
        for items in [
            [],
            [ITEM, ITEM],
            [dict(ITEM, id=1)],
            [dict(ITEM, site_ids=[1])],
            [dict(ITEM, site_ids=[0, 99])],
            [dict(ITEM, executable=True)],
            [dict(ITEM, decision="abstain")],
            [dict(ITEM, unknowns=[])],
        ]:
            with self.assertRaises(ValueError):
                validate(REPORT, dict(items=items))
        for field in ("request_sha256", "report", "prompt_sha256"):
            with self.assertRaises(ValueError):
                annotations(REPORT, {**audit(ITEM), field: "1" * 64})

    def test_no_mapping_from_reader_and_no_false_name(self):
        catalog = dict(
            object_types=[dict(label="不应命中", object_type="grid", queryable=True)]
        )
        self.assertEqual(
            annotations(REPORT, audit(ITEM), catalog)[1][ENTRY]["hints"], []
        )
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            abstain = audit(dict(ITEM, decision="abstain", title=""))
            save(REPORT, root, "example", audit=abstain)
            doc = next(Drafts(root).documents())[1]
            self.assertIn("未命名", doc["knowledge"]["guidance"])
            self.assertNotIn(ITEM["title"], doc["knowledge"]["title"])
            self.assertEqual(doc["logic_ir"]["mappings"], [])
            self.assertEqual(doc["logic_ir"]["rules"], [])
            with self.assertRaises(ValueError):
                save(REPORT, root, "example", audit=audit(ITEM))
