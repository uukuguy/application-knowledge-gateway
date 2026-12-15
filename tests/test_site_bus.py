"""Synthetic object and metric discovery, with no gateway, model or target JAR."""

from unittest import TestCase
from unittest.mock import patch
from verification.national import site_bus as bus
from verification.national.site_bus_catalog import collect


class BusDiscoveryTests(TestCase):
    def setUp(self):
        self.types = [
            dict(CODE="11", NAME_CHN="对象甲"),
            dict(CODE="22", NAME_CHN="对象乙"),
            dict(CODE="33", NAME_CHN="对象丙"),
        ]
        self.metrics = [
            dict(OBJ_ID=code, MEAS_ID="01", NAME_CHN=label, measurement_method="shared")
            for code, label in [("11", "甲量"), ("22", "乙量")]
        ]
        self.catalog = dict(types=self.types, metrics=self.metrics, methods={})
        self.data = dict(
            items=[dict(id=3, key="readA", method="shared", consumers=[0])], logic=[]
        )
        self.req = bus.object_request(self.data, self.catalog)
        self.row = dict(id=3, decision="object", role="比例", picks=[0])

    def packet(self, index):
        return bus.metric_request(
            self.req,
            self.catalog,
            [dict(id=3, index=index, concept="候选", basis="参数")],
        )

    def test_collect_only_business_catalog(self):
        def get(name, **kwargs):
            if name == "discover_national_bus":
                return dict(
                    source_fingerprint="revision", business_map=dict(version="v")
                )
            if name == "discover_national_measurements":
                return dict(
                    source_fingerprint="revision",
                    methods={"shared": dict(service="api", model_table="hidden")},
                )
            self.assertEqual(name, "search_national_directory")
            self.assertEqual(set(kwargs), {"kind", "limit", "page_index"})
            rows = {"types": self.types, "metrics": self.metrics}[kwargs["kind"]]
            return dict(
                reported_count=len(rows),
                rows=[dict(x, TABLE_NAME_ENG="hidden") for x in rows],
                next_page=None,
            )

        self.assertNotIn("hidden", str(collect(get)))
        self.metrics.append(dict(self.metrics[0]))
        with self.assertRaises(ValueError):
            collect(get)

    def test_method_is_not_unique_and_metric_is_object_scoped(self):
        self.assertEqual(self.req["items"][0]["method_matches"], [0, 1])
        self.assertEqual(self.packet(0)["metrics"], {0: {0: "甲量"}})
        with self.assertRaises(ValueError):
            bus.project(self.packet(1), self.catalog, [self.row])
        with self.assertRaises(ValueError):
            self.packet(-2)
        receipt = bus.project(self.packet(0), self.catalog, [self.row])
        self.assertEqual(receipt["bus_evidence"][0]["metrics"][0]["name"], "甲量")

    def test_object_does_not_require_metrics_or_method_match(self):
        receipt = bus.project(self.packet(2), self.catalog, [dict(self.row, picks=[])])
        h = receipt["bus_evidence"][0]
        self.assertEqual(h["label"], "对象丙")
        self.assertFalse(h["method_match"])
        self.assertEqual(h["metrics"], [])
        req = dict(
            items=[
                dict(id=0, evidence=dict(catalog_terms=[h["term"]])),
                dict(id=1, evidence=dict(catalog_terms=[])),
            ]
        )
        bus.attach(req, [h])
        self.assertEqual(req["items"][1]["bus_hypotheses"], [])
        req["items"][1]["evidence"]["catalog_terms"] = [h["term"]]
        with self.assertRaises(ValueError):
            bus.attach(req, [h])

    def test_recheck_cannot_add_candidates(self):
        verdict = dict(id=3, role="标识", decision="hint", keep=[0])
        self.assertEqual(bus.reconcile([self.row], [verdict])[0]["picks"], [])
        with self.assertRaises(ValueError):
            bus.reconcile([self.row], [dict(verdict, keep=[1])])

    def test_operand_belongs_to_its_own_call(self):
        report = dict(
            calls=[
                dict(caller="entry", callee="a"),
                dict(caller="entry", callee="b"),
                dict(caller="a", callee="api"),
                dict(caller="b", callee="api"),
            ],
            units=[dict(entry="entry", site_ids=[0, 1, 2, 3])],
            operand_sources=[
                dict(
                    method="entry",
                    x=dict(path=[0, 2], column=2),
                    y=dict(path=[1, 3], column=1),
                )
            ],
        )
        uses = bus.uses(report, self.data["items"][0], [dict(formulas=["x / y"])])
        self.assertEqual(uses[0]["call_sites"], [1])
        self.assertEqual(
            uses[0]["operands"], [dict(operand="y", column=1, path=[1, 3])]
        )

    def test_empty_quantity_hides_all_metrics(self):
        prior = dict(role="按键展示", object="对象甲", quantity="")
        with (
            patch.object(bus, "infer_role", return_value=prior),
            patch.object(
                bus, "ask", return_value=[dict(keep=[], accept_object=True)]
            ) as ask,
        ):
            result = bus.validate_role(
                self.data["items"][0],
                {},
                [],
                dict(label="对象甲", metrics=[dict(name="甲量")]),
                replay=False,
            )
        self.assertEqual(result["decision"], "object")
        self.assertEqual(ask.call_args.args[1]["items"][0]["options"], {})

    def test_disagreement_is_audited_without_promotion(self):
        first = dict(id=3, role="原假设", decision="metric", keep=[0])
        other = dict(id=3, role="反证", decision="hint", keep=[])
        for second, expected in [(other, 0), (first, 1)]:
            receipt = bus.combine_views(
                self.packet(0), self.catalog, [self.row], [first], [second]
            )
            hit = receipt["bus_evidence"][0]
            self.assertEqual(hit["label"], "对象甲")
            self.assertEqual(hit["object_reviews"], 1 + expected)
            self.assertEqual(len(hit["metrics"]), expected)
            self.assertEqual(len(hit["unresolved_metrics"]), 1 - expected)

    def test_role_prevents_non_numeric_metric_binding(self):
        for use in ("fallback", "attribute", "unknown", "quantity", "reference"):
            check = bus.apply_verdict(
                dict(id=3, role="输入列", object_fit="specific", use=use, best=1)
            )
            self.assertEqual(
                check["keep"], [1] if use in ("quantity", "reference") else []
            )

    def test_reused_object_does_not_share_metrics(self):
        pkt = self.packet(0)
        pkt["items"].append(dict(pkt["items"][0], id=4, key="readB", consumers=[1]))
        receipt = bus.project(
            pkt, self.catalog, [self.row, dict(self.row, id=4, picks=[])]
        )
        self.assertEqual(receipt["catalog"]["object_types"][0]["field_labels"], [])
        a, b = receipt["bus_evidence"]
        self.assertEqual(len(a["metrics"]), 1)
        self.assertFalse(b["metrics"])
