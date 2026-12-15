"""End-to-end controls for returned sets, scoped catalog routes and evidence-based naming."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from analyzer import contextual as ctx, grounding, metrics
from analyzer.semantic import annotations, contextual_data, validate
from analyzer.field import encode
from analyzer.receive import unpack
from workbench.expressions import SCHEMA, unit_view
from .lineage import run_fixture, variant
from .returns import BASE, HEAVY, FIXTURE, scan, selected
from .verify import BUILD, ROOT


class SelectedTests(TestCase):
    def setUp(self):
        self.report = json.loads((BUILD / "returns/report.json").read_text())
        self.raw = json.loads((ROOT / "values/catalog.json").read_text())
        self.inputs = dict(
            rows=json.loads((ROOT / "values/row-contract.json").read_text()),
            dictionary=json.loads((ROOT / "values/metric-dictionary.json").read_text()),
        )

    def test_equality_and_selected_column(self):
        with TemporaryDirectory() as tmp:
            for idx, (before, after, expected) in enumerate(
                [
                    ("* 10 >= rating * 9L", "* 100 >= rating * 91L", []),
                    ("* 10 >= rating * 9L", "* 10 > rating * 9L", []),
                    ("* 10 >= rating * 9L", "* 10 < rating * 9L", ["L2", "L3"]),
                    ("result.add(line[0]);", "result.add(line[1]);", ["500"]),
                    (
                        "result.add(line[0]);",
                        "result.add(line[0]); result.clear();",
                        None,
                    ),
                ]
            ):
                folder = Path(tmp) / str(idx)
                folder.mkdir()
                service = variant(folder, before, after)
                r = scan(folder, service)
                item = r["returns"][HEAVY]
                if expected is None:
                    self.assertIn("gap", item)
                    data = contextual_data(r, "", True)
                    grounding.prepare(r, data, self.raw, None)
                    i = next(j for j, u in enumerate(r["units"]) if u["entry"] == HEAVY)
                    self.assertFalse(data["candidates"][i]["allow_title"])
                    continue
                self.assertEqual(selected(r, FIXTURE), expected)
                self.assertEqual(
                    run_fixture(service).stdout.splitlines()[4],
                    "[" + ", ".join(expected) + "]",
                )
        self.assertEqual(selected(self.report, FIXTURE), ["L1"])

    def test_guards_and_signed_long(self):
        with TemporaryDirectory() as tmp:
            props = Path(tmp) / "input.properties"
            for rating in ("0", "-1", ""):
                change = "L1," + rating + ";L2,100;L3,80" if rating else "L2,100;L3,80"
                props.write_text("ratings=" + change + "\n")
                with self.assertRaisesRegex(ValueError, "non-positive"):
                    selected(self.report, FIXTURE | dict(ratings=change))
                self.assertIn("IllegalStateException", run_fixture(BASE, props).stderr)
            for value in ("-90", "-89", "-9223372036854775808"):
                lines = "L1,500," + value + ";L2,220,20;L3,500,-40"
                props.write_text("lines=" + lines + "\n")
                actual = selected(self.report, FIXTURE | dict(lines=lines))
                self.assertEqual(
                    run_fixture(BASE, props).stdout.splitlines()[4],
                    "[" + ", ".join(actual) + "]",
                )

    def test_corrupt_selection_or_reduction_rejected(self):
        raw = json.loads((BUILD / "returns/scan.json").read_text())
        for shape, key in [
            ("selection", "insert"),
            ("selection", "column"),
            ("selection", "skip"),
            ("fold", "parse"),
            ("fold", "update"),
            ("fold", "get"),
        ]:
            payload = deepcopy(raw["payload"])
            (value,) = [
                item[shape] for item in payload["returns"].values() if shape in item
            ]
            value[key] += 1
            with self.assertRaises(ValueError):
                unpack(
                    encode(
                        dict(
                            payload=payload, sha256=sha256(encode(payload)).hexdigest()
                        )
                    )
                )

    def test_no_object_from_function_label_or_unrelated_builder(self):
        data = contextual_data(self.report, "", False)
        catalog = ctx.project_catalog(self.raw)
        i = next(j for j, u in enumerate(self.report["units"]) if u["entry"] == HEAVY)
        candidate = data["candidates"][i]
        self.assertEqual(set(ctx.hits(data, candidate, catalog)), {"line", "rating"})
        for path in data["argument_paths"]:
            path.clear()
        self.assertNotIn("rating", ctx.hits(data, candidate, catalog))
        self.assertEqual(set(ctx.hits(data, candidate, catalog)), {"line"})
        for reader in candidate["reader_labels"]:
            data["observations"][reader] = [[0, "string_argument", "ratings"]]
        self.assertNotIn("rating", ctx.hits(data, candidate, catalog))

    def test_grounded_replay_rejects_spurious_titles_and_calculations(self):
        data = contextual_data(self.report, "", True)
        metrics.attach(self.report, self.raw, self.inputs, data)
        grounding.prepare(self.report, data, self.raw, self.inputs)
        catalog = ctx.project_catalog(self.raw)
        count = 0

        def respond(request):
            nonlocal count
            self.assertNotIn("goas/", json.dumps(request))
            response = dict(items=[])
            for c in request["candidates"]:
                count += int(c["allow_title"])
                item = dict(
                    id=c["id"],
                    decision="abstain",
                    title="",
                    catalog_refs=[],
                    question="还有哪些依据？",
                    unknowns=["未核实"],
                )
                response["items"].append(item)
            if any(not c["allow_title"] for c in request["candidates"]):
                altered = deepcopy(response)
                idx = next(
                    i
                    for i, c in enumerate(request["candidates"])
                    if not c["allow_title"]
                )
                altered["items"][idx].update(
                    decision="suggest",
                    title="测试",
                    catalog_refs=list(request["candidates"][idx]["catalog_hits"]),
                )
                with self.assertRaisesRegex(ValueError, "without local operation"):
                    grounding.bind(request, altered)
            return grounding.bind(request, response)

        items, trace = ctx.run(self.report, data, catalog, {}, respond, validate)
        self.assertEqual(count, 5)
        audit = dict(
            grounding=grounding.SCHEMA,
            items=items,
            stages=trace,
            model="offline",
            report=ctx.digest(self.report),
            catalog=ctx.digest(self.raw),
            profile="a" * 64,
            request_sha256=ctx.digest(trace),
            prompt_sha256=sha256(grounding.SYSTEM.encode()).hexdigest(),
            expression_schema=SCHEMA,
            context_chars=0,
            context_digest=ctx.digest(""),
            prior=None,
            masked=True,
            metric_inputs=self.inputs,
        )
        annotations(self.report, audit, self.raw)
        i = next(j for j, u in enumerate(self.report["units"]) if u["entry"] == HEAVY)
        view = unit_view(self.report, self.report["units"][i], "offline")
        self.assertEqual(len(view["trees"]), 1)
        self.assertIn("≥", items[i]["basis"])
        self.assertIn("当前行[0]", items[i]["basis"])
        for k, v in (
            ("basis", "临时填入的推测"),
            ("site_ids", []),
            ("unit_refs", [123]),
        ):
            altered = deepcopy(audit)
            altered["items"][i][k] = v
            with self.assertRaisesRegex(ValueError, "changed static basis"):
                annotations(self.report, altered, self.raw)
