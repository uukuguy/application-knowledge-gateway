import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from verification.national.site_portable import portable_catalog, public_schema
from verification.national.site_directory import ask, offline_root


class PortableTests(unittest.TestCase):
    def test_remove_source_identity(self):
        cat = dict(
            types=[dict(CODE="private", NAME_CHN="测试", other="private")],
            metrics=[
                dict(
                    OBJ_ID="private",
                    MEAS_ID="private",
                    NAME_CHN="测试量",
                    measurement_method="read",
                )
            ],
            methods={"read": dict(service="test", endpoint="private")},
            source="private",
            map_version="test",
        )
        safe = portable_catalog(cat)
        self.assertNotIn("private", str(safe))
        self.assertEqual(safe["types"][0]["CODE"], safe["metrics"][0]["OBJ_ID"])
        cat["types"] *= 2
        with self.assertRaises(ValueError):
            portable_catalog(cat)

    def test_schema(self):
        self.assertEqual(
            public_schema(
                {
                    "examples": ["abc"],
                    "items": [
                        {"default": "abc", "type": "string", "description": "abc"}
                    ],
                }
            ),
            {"items": [{"type": "string"}]},
        )

    def test_missing_cache_never_calls_model(self):
        with TemporaryDirectory() as tmp:
            token = offline_root.set(Path(tmp))
            try:
                with self.assertRaises(ValueError):
                    ask("x", {}, "", {})
                with self.assertRaises(FileNotFoundError):
                    ask("x", {}, "", {}, replay=True)
            finally:
                offline_root.reset(token)

    def test_metric_trial_uses_paths_without_prior_prose(self):
        from verification.national.site_rank_trial import evidence_packet

        report = dict(
            calls=[dict(caller="entry", callee="read")],
            units=[dict(site_ids=[0], entry="entry")],
            operand_sources=[dict(method="entry", y=dict(column=1, path=[0]))],
        )
        row = dict(
            id=0, consumers=[0], object_index=2, concept="hypothesis", basis="guess"
        )
        packet = dict(
            items=[row], logic=[dict(formulas=["x/y"])], metrics={2: {7: "sample"}}
        )
        result = evidence_packet(packet, report)
        item = result["items"][0]
        self.assertNotIn("concept", item)
        self.assertNotIn("basis", item)
        self.assertEqual(
            item["uses"],
            [
                dict(
                    consumer=0,
                    call_sites=[0],
                    operands=[dict(operand="y", column=1, path=[0])],
                )
            ],
        )
        row["basis"] = "different"
        self.assertEqual(result, evidence_packet(packet, report))
        report["units"][0]["entry"] = "unrelated"
        with self.assertRaisesRegex(ValueError, "missing consumer path"):
            evidence_packet(packet, report)
