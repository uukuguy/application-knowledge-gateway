"""Public synthetic metadata only. No network calls or real catalog exports."""

import asyncio
from copy import deepcopy
import json
from unittest import TestCase

from akg.knowledge import digest
from analyzer.snapshot_catalog import collect, DISCOVER, DESCRIBE
from workbench import catalog_review as review


class FakeCatalog:
    def __init__(self):
        self.calls = []
        self.revision = "e" * 64
        self.source = dict(
            driver="sqlite",
            source_instance="local-business-copy",
            service_instance="fake-test-provider",
            data_environment="historical_copy",
        )
        self.obj = dict(
            object_type="inventory",
            label="库存",
            queryable=True,
            exploration=dict(table="SECRET_TABLE"),
        )
        self.col = dict(
            name="SECRET_COL",
            data_type="INTEGER",
            semantic_status="declared",
            business_definitions=[dict(PROPERTY_NAME_CHN="数量", NOTES="OMIT_THIS")],
            declared_links=[
                dict(
                    target_key_exists=True,
                    target_key="CODE",
                    target_table="SECRET_DICTIONARY",
                )
            ],
            gateway_relations=[],
        )
        self.table = dict(
            table_ref="SECRET_TABLE",
            physical_schema_verified=True,
            metadata_complete=True,
            readable=True,
            registered_business_objects=[self.obj],
            columns=[self.col],
            primary_key=[],
            estimated_rows=999999999,
        )
        self.change = False
        self.source_changed = False

    async def __call__(self, name, args):
        self.calls.append(name)
        if name == "discover_gateway":
            return dict(
                status="ok",
                data=dict(
                    contract_revision="f" * 64
                    if self.change and len(self.calls) > 1
                    else self.revision,
                    tools=[
                        dict(name=n, selection=dict(provider_id="epri-catalog"))
                        for n in (DISCOVER, DESCRIBE)
                    ],
                ),
            )
        if name == "describe_gateway_contract":
            assert args["expected_revision"] == self.revision
            return dict(
                status="ok",
                data=dict(
                    name=args["tool_name"],
                    contract_revision=self.revision,
                    input_schema=dict(
                        properties=dict(expected_data_environment={}),
                        required=["table"] if args["tool_name"] == DESCRIBE else [],
                    ),
                ),
            )
        assert args.get("expected_data_environment") == "historical_copy"
        if name == DISCOVER:
            data = dict(object_types=[self.obj])
        elif name == DESCRIBE and args == {
            "table": "SECRET_TABLE",
            "expected_data_environment": "historical_copy",
        }:
            data = deepcopy(self.table)
        else:
            raise AssertionError("unexpected request")
        rev = "a" if self.source_changed and name == DESCRIBE else "b"
        return dict(
            status="ok",
            data=dict(data, source_revision="sqlite-v1:" + rev * 64),
            provenance=self.source,
        )


class CatalogTests(TestCase):
    def test_only_project_metadata(self):
        fake = FakeCatalog()
        result = asyncio.run(collect(fake, ["inventory"]))
        self.assertEqual(fake.calls.count(DESCRIBE), 1)
        self.assertNotRegex(json.dumps(result), "SECRET|OMIT_THIS|999999999")
        col = result["objects"][0]["columns"][0]
        self.assertEqual((col["reference"], col["type"]), ("code", "integer"))
        fake.col["declared_links"][0]["target_key_exists"] = False
        again = asyncio.run(collect(fake, ["inventory"]))
        self.assertEqual(again["objects"][0]["columns"][0]["reference"], "unresolved")
        self.assertNotEqual(digest(result), digest(again))

    def test_no_cross_revision_or_foreign_sources(self):
        for edit in (
            lambda c: setattr(c, "change", True),
            lambda c: setattr(c, "source_changed", True),
            lambda c: c.source.update(source_instance="unapproved"),
            lambda c: c.source.update(driver="other"),
            lambda c: c.source.update(data_environment="unknown"),
            lambda c: c.source.update(data_environment="live_production"),
            lambda c: c.table.update(table_ref="unknown"),
            lambda c: c.table.update(registered_business_objects=[]),
            lambda c: c.table.update(metadata_complete=False),
            lambda c: c.obj.update(queryable=False),
        ):
            fake = FakeCatalog()
            edit(fake)
            with self.assertRaises(ValueError):
                asyncio.run(collect(fake, ["inventory"]))
        for selected in ([], ["bad;object"], ["inventory"] * 2):
            fake = FakeCatalog()
            with self.assertRaises(ValueError):
                asyncio.run(collect(fake, selected))
            self.assertFalse(fake.calls)

    def test_projection_contract_rejects_raw_values(self):
        snapshot = asyncio.run(collect(FakeCatalog(), ["inventory"]))
        for edit in (
            lambda s, o, c: s.update(rows=[]),
            lambda s, o, c: s.update(snapshot=""),
            lambda s, o, c: s.update(provider="fixture"),
            lambda s, o, c: o.update(values=[1]),
            lambda s, o, c: o.update(label="<script>"),
            lambda s, o, c: s["objects"].append(o),
            lambda s, o, c: o["columns"].append(c),
            lambda s, o, c: c.update(name="UNAPPROVED"),
            lambda s, o, c: c.update(reference="none", primary=1),
            lambda s, o, c: c.update(type="VARCHAR(255)"),
        ):
            changed = deepcopy(snapshot)
            obj = changed["objects"][0]
            edit(changed, obj, obj["columns"][0])
            with self.assertRaises(ValueError):
                review.validate(changed)

    def test_never_infer_from_a_method_or_choose_an_ambiguous_name(self):
        snapshot = asyncio.run(collect(FakeCatalog(), ["inventory"]))
        link = dict(
            label="库存", term="inventory", sites=[0], metrics=[], attributes=[]
        )
        self.assertIsNone(review.compare(snapshot, [link]))
        link["metrics"].append(dict(field="数量", code="SYN.COUNT", unit="1"))

        def group():
            return review.compare(snapshot, [link])["groups"][0]

        self.assertEqual(group()["alternatives"][0]["fields"][0]["status"], "code")
        obj = snapshot["objects"][0]
        col = obj["columns"][0]
        col.update(reference="none")
        self.assertEqual(
            group()["alternatives"][0]["fields"][0]["status"], "unit_unknown"
        )
        obj["columns"].append(dict(col, ref=digest("other")))
        self.assertEqual(group()["alternatives"][0]["fields"][0]["status"], "ambiguous")
        obj["columns"][0]["label"] = None
        obj["columns"][1]["label"] = "剩余数量"
        self.assertEqual(
            group()["alternatives"][0]["fields"][0]["status"], "incomplete"
        )
        obj.update(label="商品")
        self.assertEqual(group()["status"], "name_conflict")
        self.assertFalse(group()["alternatives"][0]["fields"])
        obj.update(id="unknown")
        self.assertEqual(group()["status"], "missing")
        obj.update(label="甲库存")
        snapshot["objects"].append(dict(obj, id="other", label="乙库存"))
        self.assertEqual(group()["status"], "ambiguous")
