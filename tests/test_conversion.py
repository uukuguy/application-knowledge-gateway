from base64 import b64decode
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from workbench.conversion import convert
from workbench.drafts import Conflict, InvalidDraft


class ConversionTests(TestCase):
    def setUp(self):
        self.info = dict(
            base="source",
            sheet={"source": "audit"},
            gap="单位未知",
            plan=dict(
                shape="integer",
                sources={"sample": "text"},
                expression=["int", ["read", "sample"]],
            ),
        )
        source = patch("workbench.conversion.design", return_value=self.info)
        source.start()
        self.addCleanup(source.stop)
        self.q = dict(
            key="unit",
            action="trial",
            base="source",
            confirmed=True,
            design=dict(title="合成", description="只读测试", name="sample"),
            batch={"sample": "13"},
        )

    def test_export_is_bound_to_source_fields_and_sample(self):
        t = convert(None, self.q)
        self.assertEqual(t["result"], 13)
        self.assertFalse(t["production_authorized"])
        q = dict(self.q, action="export", revision=t["revision"])
        first = convert(None, q)
        self.assertEqual(first, convert(None, q))
        with ZipFile(BytesIO(b64decode(first["archive"]))) as z:
            self.assertIn("__main__.py", z.namelist())
            self.assertTrue(any(n.endswith("/gateway.json") for n in z.namelist()))
        for change in [
            dict(base="other"),
            dict(batch={"sample": "14"}),
            dict(design=dict(q["design"], name="other")),
        ]:
            with self.assertRaises(Conflict):
                convert(None, dict(q, **change))

    def test_invalid_or_unconfirmed_inputs(self):
        for change in [
            dict(confirmed=False),
            dict(batch={}),
            dict(batch={"sample": "bad"}),
            dict(design=dict(self.q["design"], name="../outside")),
            dict(action="suggest"),
        ]:
            with self.assertRaises(InvalidDraft):
                convert(None, dict(self.q, **change))
        self.info["plan"] = None
        with self.assertRaises(InvalidDraft):
            convert(None, self.q)


class JavaConversionTests(TestCase):
    def setUp(self):
        self.entry = "app/Service.read:(ILjava/lang/String;)Ljava/util/Set;"
        self.report = dict(
            units=[
                dict(
                    entry=self.entry,
                    anchors=["dcloud/bigdata/measure/DevMeasureHis.read:()I"],
                    evidence_methods=[self.entry],
                )
            ],
            facts={
                self.entry: [],
                "app/Service.<init>:(Ldcloud/bigdata/measure/DevMeasureHis;)V": [],
            },
            classes={"app/Service": dict(artifact=0)},
            artifacts=[dict(name="service.jar", sha256="f" * 64)],
        )

    def test_exact_target_and_no_caller_selected_code(self):
        from workbench.java_conversion import recover, export

        binding = recover(self.report, self.entry, None)
        self.assertIn(
            "new app.Service(bus).read(Integer.parseInt(args[0]), args[1])",
            binding["code"],
        )
        self.assertEqual(list(binding["properties"]), ["arg0", "arg1"])
        info = dict(base="a", sheet=dict(source="scan"), java=binding, gap="unknown")
        payload = export(info, dict(title="test", name="tool", description="synthetic"))
        with ZipFile(BytesIO(b64decode(payload["archive"]))) as z:
            self.assertEqual(
                set(z.namelist()),
                {
                    "Host.java",
                    "Selected.java",
                    "provider.py",
                    "contract.json",
                    "README.txt",
                },
            )
        self.assertIn("gap", recover(self.report, self.entry, "app/Other.read:()I"))

    def test_ambiguous_constructor_is_a_gap(self):
        from workbench.java_conversion import recover

        self.report["facts"]["app/Service.<init>:()V"] = []
        self.assertIn("gap", recover(self.report, self.entry, None))


class IndependentTests(TestCase):
    def test_no_automatic_fallback_or_application_dependency(self):
        from workbench.independent_java import generate, CODEC

        entry = "app/Service.read:()I"
        anchor = "dcloud/bigdata/measure/DevMeasureHis.PwrgridMeasure:(Ldcloud/bigdata/measure/MeasDataRequest;)Lcom/alibaba/fastjson/JSONObject;"
        source = "goas/Repository.read:()Ljava/lang/String;"
        reader = "goas/BusReader.read:()Ljava/lang/String;"
        report = dict(
            classes={k: dict(sha256=v) for k, v in CODEC.items()},
            calls=[
                dict(caller=entry, callee=source),
                dict(caller=source, callee=reader),
                dict(caller=reader, callee=anchor),
            ],
            facts={source: [[1, "string_argument", "sample"]], reader: []},
            argument_paths=[[], [1], []],
        )
        plan = dict(
            shape="integer",
            expression=["int", ["read", source]],
            sources={source: "text"},
            units=[entry],
        )
        binding = dict(
            entry=entry, anchors=[anchor], code="original", dependencies=["app.jar"]
        )
        result = generate(report, binding, plan)
        self.assertEqual(result["dependencies"], [])
        self.assertNotIn("goas.", result["code"])
        self.assertNotIn("dcloud", result["code"])
        self.assertNotIn("sample", result["code"])
        self.assertIn("bus.read(Input.INPUT_0)", result["code"])
        self.assertEqual(result["reads"][0]["input"], "INPUT_0")
        self.assertIn('request("sample")', result["adapter"])
        self.assertIn("BusinessProgram.run", result["adapter"])
        report["facts"][source].append([1, "string_argument", "ambiguous"])
        self.assertIsNone(generate(report, binding, plan))
        report["facts"][source].pop()
        report["classes"]["goas/BusReader"]["sha256"] = "changed"
        self.assertIsNone(generate(report, binding, plan))
        with patch(
            "workbench.conversion.design",
            return_value=dict(base="a", java=binding, independent=None),
        ):
            with self.assertRaises(InvalidDraft):
                convert(
                    None,
                    dict(
                        key="k",
                        base="a",
                        action="independent",
                        confirmed=True,
                        design=dict(name="sample", title="示例", description="仅测试"),
                    ),
                )
