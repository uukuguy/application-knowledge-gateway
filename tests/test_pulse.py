"""Synthetic evidence checks. No gateway, JVM, model or target application."""

from unittest import TestCase

from analyzer import contextual
from verification.national import alignment


class PulseTests(TestCase):
    def test_only_anchor_matches_the_full_method_alias(self):
        data = dict(
            anchor_sites=[1],
            argument_paths=[[], []],
            sites=[
                dict(caller="x", callee="app.ReaderSample:()I"),
                dict(caller="x", callee="bus.ReadWindow:()I"),
            ],
        )
        catalog = {
            "object": dict(aliases=["ReadWindow"]),
            "other": dict(aliases=["ReaderSample"]),
        }
        candidate = dict(site_ids=[0, 1], reader_labels=[])
        self.assertEqual(contextual.hits(data, candidate, catalog), {"object": [1]})
        candidate["site_ids"] = [0]
        self.assertEqual(contextual.hits(data, candidate, catalog), {})

    def test_counterexample_does_not_override_a_model_guess(self):
        train = [
            dict(sequence=[5, 9, -1], frame="5,-1"),
            dict(sequence=[1, 5, 3], frame="1,1"),
        ]
        held = [dict(sequence=[3, 1, 6, 2], frame="3,1")]
        rows = [
            dict(id=0, function="min", basis="test"),
            dict(id=1, function="min", basis="test"),
        ]
        request = alignment.counterexamples(train, rows)
        self.assertEqual(request["items"][0]["mismatches"], [0])
        self.assertNotIn(held[0], request["trials"])
        self.assertEqual(
            [r["function"] for r in alignment.verify(rows, train, held)],
            ["unknown", "min"],
        )
        rows[0]["function"] = "first"
        self.assertEqual(alignment.verify(rows, train, held)[0]["function"], "first")
        with self.assertRaises(ValueError):
            alignment.verify(rows, train, train)
        held[0]["frame"] = "1,3"
        self.assertEqual(
            [r["function"] for r in alignment.verify(rows, train, held)],
            ["unknown", "unknown"],
        )

    def test_reject_missing_duplicate_or_injected_function(self):
        req = alignment.request([dict(sequence=[1, 1], frame="1")])
        row = dict(id=0, function="min", basis="test")
        for rows in (
            [],
            [row, row],
            [dict(row, id=False)],
            [dict(row, function="unregistered")],
        ):
            with self.assertRaises(ValueError):
                alignment.validate(req, dict(items=rows))
        result = alignment.verify(
            [row], req["trials"], [dict(sequence=[2, 2], frame="2")]
        )
        self.assertEqual(result[0]["function"], "unknown")
