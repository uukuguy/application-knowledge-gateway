from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from workbench.java_conversion import component_revisions
from workbench.bus_contract import gaps, assess, usage
from verification.probes.bus_clients import stage


class RevisionTests(TestCase):
    def setUp(self):
        self.op = dict(
            source_service="dcloud.bigdata.measure.DevMeasureHis",
            source_method="AclineDevMeasure",
        )
        self.binding = dict(
            code="example",
            adapter="adapter",
            codec="goas-synthetic/1",
            mode="independent",
            anchors=[
                "dcloud/bigdata/measure/DevMeasureHis.AclineDevMeasure:(Ldcloud/bigdata/measure/MeasDataRequest;)Lcom/alibaba/fastjson/JSONObject;"
            ],
            reads=[dict(input="INPUT_0", key="lines", method="AclineDevMeasure")],
        )

    def test_adapter_evidence_includes_input_mapping_and_codec(self):
        before = component_revisions(self.binding)
        for change in [
            dict(codec="other"),
            dict(anchors=[]),
            dict(adapter="other"),
            dict(reads=[dict(self.binding["reads"][0], key="other")]),
        ]:
            after = component_revisions(dict(self.binding, **change))
            self.assertEqual({k for k in after if after[k] != before[k]}, {"adapter"})

    def test_host_changes_do_not_change_program_or_mapping(self):
        before = component_revisions(self.binding)
        with TemporaryDirectory() as tmp:
            provider = Path(tmp) / "provider.py"
            provider.write_bytes(b"# alternate")
            with patch("workbench.java_conversion.PROVIDER", provider):
                after = component_revisions(self.binding)
        self.assertEqual({k for k in after if after[k] != before[k]}, {"host"})

    def test_method_name_never_proves_binding(self):
        doc = dict(binding=self.binding, production_authorized=False)
        (candidate,) = gaps(doc, self.op)
        self.assertTrue(candidate["method_candidate"])
        self.assertIn("verified_request_mapping", candidate["missing"])
        self.binding["anchors"] = ["other/Service.AclineDevMeasure:()I"]
        self.assertFalse(gaps(doc, self.op)[0]["method_candidate"])
        with self.assertRaises(ValueError):
            gaps(dict(doc, production_authorized=True), self.op)

    def test_unpinned_bundle_stops_before_installation(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "manifest.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "manifest"):
                stage(root, "wrong", root / "out")
            self.assertFalse((root / "out").exists())

    def test_usage_follows_call_site_and_not_source_order(self):
        self.binding["reads"][0]["sites"] = [1, 0]
        calls = [
            dict(caller="r", callee=self.binding["anchors"][0]),
            dict(caller="a", callee="r"),
        ]
        plan = dict(
            sources={"b": "rows", "a": "rows"},
            expression=[
                "select",
                dict(source="a", key=0, column=2),
                dict(source="b", key=0, column=1),
                10,
                9,
            ],
        )
        check = assess(self.binding, plan, calls)
        self.assertFalse(check["binding_ready"])
        self.assertEqual(
            check["inputs"][0]["usage"], "筛选值，第 1 列关联，第 3 列取值"
        )
        self.assertIn("比较基准", usage(plan["expression"], "b"))
        self.assertEqual(len(check["required_params"]), 8)
        calls[0]["caller"] = "unrelated"
        with self.assertRaises(ValueError):
            assess(self.binding, plan, calls)

    def test_missing_or_changed_descriptor_has_no_candidate(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.json"
            with patch("workbench.bus_contract.DESCRIPTOR", path):
                for content in (None, '{"descriptor_sha256":"wrong"}', "{"):
                    if content is not None:
                        path.write_text(content)
                    check = assess(self.binding, {}, [])
                    self.assertEqual(check["status"], "unavailable")
                    self.assertNotIn("inputs", check)
                    self.assertFalse(check["production_authorized"])
