"""Synthetic directory contracts only. No network, model, SDK or real data."""

import unittest

from verification.national.package_site import sources
from verification.national.site_dir_bind import link_event
from verification.national.site_dir_expand import pages
from verification.national.site_dir_review import project, scoped
from verification.national.site_dir_search import search
from verification.national.site_dir_select import candidates, validate


class DirectoryTests(unittest.TestCase):
    def test_bundle_excludes_control(self):
        names = {p.name for p in sources()}
        self.assertTrue({"site_directory.py", "site_gateway.py"} <= names)
        self.assertFalse({"site_fetch.py", "gateway.py", "GoasBus.java"} & names)

    def test_revision_and_query_coverage(self):
        calls = []

        def get(tool, **args):
            self.assertEqual(tool, "search_gateway_national_catalog")
            self.assertEqual(args.get("expected_revision"), "a" if calls else None)
            calls.append(args["kind"])
            return dict(
                revision="a",
                query_hits=[
                    dict(query=q, rows=[], next_offset=12) for q in args["queries"]
                ],
            )

        data = search(get, ["样本"])
        self.assertEqual(calls, ["types", "tables", "metrics", "fields"])
        self.assertEqual(data["hits"]["样本"]["tables"]["next_offset"], 12)
        calls.clear()

        def drift(*a, **kw):
            result = get(*a, **kw)
            if len(calls) > 1:
                result["revision"] = "b"
            return result

        with self.assertRaises(ValueError):
            search(drift, ["样本"])

    def test_page_contract(self):
        def get(tool, page_index, **kwargs):
            self.assertEqual(tool, "search_national_directory")
            return dict(
                reported_count=2,
                rows=[page_index],
                next_page=2 if page_index == 1 else None,
            )

        self.assertEqual(pages(get, "fields"), [1, 2])
        with self.assertRaises(ValueError):
            pages(lambda *a, **k: dict(reported_count=2, rows=[1]), "fields")

    def test_route_cannot_seed_unreturned_table(self):
        data = dict(
            request=dict(items=[dict(id=3, terms=[], method="read")], logic=[]),
            routes=dict(read=dict(model_table="hidden")),
        )
        _, offers = candidates(data)
        self.assertEqual(offers, {"3": []})
        validate([dict(id=3, index=-1)], offers)
        with self.assertRaises(ValueError):
            validate([dict(id=3, index=0)], offers)

    def test_scoped_metric_and_window(self):
        metric = dict(TABLE_NAME_ENG="T", OBJ_ID="O", MEAS_ID="M", NAME_CHN="值")
        detail = dict(
            table=dict(TABLE_NAME_ENG="T", OBJECT_CODE="O"),
            metrics=[metric, dict(metric, OBJ_ID="X")],
            by_table=[metric],
        )
        self.assertEqual(scoped(detail), [metric])
        item = dict(
            id=3,
            route=True,
            method="read",
            table="T",
            object_label="样本",
            options={0: "指标 值"},
        )
        req = dict(items=[item, dict(item, id=4, table="X")])
        rows = [
            dict(id=3, decision="candidate", options=[0]),
            dict(id=4, decision="abstain", options=[]),
        ]
        catalog = project(req, rows)
        self.assertEqual(len(catalog["object_types"]), 1)
        index = dict(routes=dict(read=dict(model_table="T")))
        index["request"] = dict(items=[dict(method="read", key="src")])
        event = dict(method="read", metric_id="M", source="src")
        self.assertIsNone(
            link_event(catalog, index, {"T": detail}, dict(event, source="other"))
        )
        self.assertEqual(link_event(catalog, index, {"T": detail}, event), event)
        detail["by_table"] = [dict(metric, NAME_CHN="其他")]
        self.assertIsNone(link_event(catalog, index, {"T": detail}, event))
        rows[0]["options"] = [1]
        with self.assertRaises(ValueError):
            project(req, rows)

    def test_blind_objects_exclude_directory_material(self):
        from unittest.mock import patch
        from verification.national.site_layers import infer_objects

        read = dict(id=8, key="x", method="read", consumers=[3])
        search_data = dict(
            request=dict(items=[dict(**read, terms=["表名"])], logic=[]),
            hits={"表名": {}},
        )
        with patch("verification.national.site_layers.ask") as ask:
            infer_objects(search_data)
            self.assertEqual(ask.call_args.args[1], dict(items=[read], logic=[]))

    def test_missing_table_keeps_concept(self):
        from verification.national.site_layers import layered_packet, classify

        read = dict(id=8, key="x", method="read", consumers=[3], terms=[])
        search_data = dict(request=dict(items=[read], logic=[]), routes={})
        obj = dict(id=8, concept="对象甲", basis="消费端", relevance="possible")
        req = layered_packet(search_data, {}, [dict(id=8, index=-1)], [obj])
        row = dict(id=8, fit="unresolved", options=[], basis="无表")
        result = classify(req, [row])[0]
        self.assertEqual(result["concept"], "对象甲")
        self.assertEqual(result["decision"], "abstain")
        with self.assertRaises(ValueError):
            classify(req, [dict(row, options=[0])])

    def test_model_cannot_declare_its_own_route(self):
        from verification.national.site_layers import classify

        item = dict(
            id=1,
            table="TT",
            route=False,
            options={0: "字段 甲"},
            truncated=["tables"],
            hypothesis=dict(concept="对象甲", basis="方法", relevance="strong"),
        )
        row = dict(id=1, fit="declared", options=[0], basis="测试")
        for route, fit, expected in [
            (False, "declared", "abstain"),
            (False, "plausible", "abstain"),
            (True, "conflict", "abstain"),
            (True, "declared", "candidate"),
        ]:
            r = classify(dict(items=[dict(item, route=route)]), [dict(row, fit=fit)])[0]
            self.assertEqual(r["decision"], expected)
            self.assertEqual(r["options"], [0] if expected == "candidate" else [])
            self.assertEqual(r["hints"], ["字段 甲"] if fit == "plausible" else [])

    def test_bounded_catalog_continuation(self):
        from verification.national.site_dir_search import extend_objects
        from copy import deepcopy

        first = dict(
            revision="a",
            hits={
                "词组": dict(
                    types=dict(rows=[], next_offset=None),
                    tables=dict(rows=[{"n": 1}], next_offset=12),
                )
            },
        )

        def page(tool, **kwargs):
            self.assertEqual(kwargs["kind"], "tables")
            self.assertEqual(kwargs["expected_revision"], "a")
            self.assertEqual(kwargs["offset"], 12)
            return dict(
                revision="a",
                query_hits=[
                    dict(query="词组", rows=[dict(attributes={"n": 2})], next_offset=24)
                ],
            )

        result = deepcopy(first)
        extend_objects(page, result)
        hit = result["hits"]["词组"]["tables"]
        self.assertEqual(hit["rows"], [{"n": 1}, {"n": 2}])
        self.assertEqual(hit["next_offset"], 24)
        with self.assertRaises(ValueError):
            extend_objects(lambda *a, **kw: dict(page(*a, **kw), revision="b"), first)

    def test_unresolved_table_cannot_prime_business_review(self):
        from verification.national.site_layers import business_hint

        hit = dict(
            site=2,
            concept="电量",
            object_basis="参与差值计算",
            relevance="possible",
            truncated=[],
            scope="待核",
            review="abstain",
            route=False,
            table_fit="unresolved",
            table="T_YEAR",
            label="特定年份表",
            basis="特定年份表仅词面匹配",
            field_hypotheses=["特定年份表的列"],
            consumers=[7],
            key="energy",
        )
        clue = business_hint(hit)
        self.assertEqual(clue["concept"], "电量")
        self.assertNotIn("特定年份表", str(clue))
        self.assertNotIn("table", clue)
        self.assertNotIn("table", business_hint(dict(hit, review="candidate")))
        self.assertEqual(
            business_hint(dict(hit, review="candidate", route=True))["table"], "T_YEAR"
        )
