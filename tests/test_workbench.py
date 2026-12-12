"""Exercise the loopback workbench using only the checked-in synthetic inventories."""

from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from threading import Thread
from unittest import TestCase

from akg.knowledge import card
from workbench.server import ASSETS, LIMIT, Workbench


class WorkbenchTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Workbench)
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        Thread(target=cls.server.serve_forever, daemon=True).start()

    def request(self, path, body=None, **headers):
        client = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            client.request("GET" if body is None else "POST", path, body, headers)
            response = client.getresponse()
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            return response.status, response.read()
        finally:
            client.close()

    def test_assets_and_boundaries(self):
        for path in ASSETS:
            with self.subTest(path=path):
                status, body = self.request(path)
                self.assertEqual(status, 200)
                self.assertTrue(body)
        for path in ("/../README.md", "/.git/config", "/server.py", "/verification/input.json"):
            self.assertEqual(self.request(path)[0], 404)
        self.assertEqual(self.request("/", Host="example.org")[0], 403)
        self.assertEqual(self.request("/api/compare", "{}", Origin="https://example.org")[0], 403)

    def test_results(self):
        status, payload = self.request("/api/workspace")
        self.assertEqual(status, 200)
        workspace = json.loads(payload)
        self.assertEqual(workspace["unit"], card())
        cases = {"changed": "different", "derived": "sample_match", "partial": "inconclusive"}
        for name, expected in cases.items():
            pair = dict(reference=workspace["reference"], candidate=workspace["samples"][name])
            status, raw = self.request(
                "/api/compare", json.dumps(pair), **{"Content-Type": "application/json"}
            )
            result = json.loads(raw)
            self.assertEqual(status, 200)
            self.assertEqual(result["status"], expected)
            self.assertFalse(result["executable"])
            if name == "changed":
                self.assertEqual(len(result["differences"]), 3)
            if name == "partial":
                self.assertIn("coverage", result["blockers"])

    def test_invalid_uploads_are_rejected_without_echoing_input(self):
        self.assertEqual(self.request("/api/compare", "private")[0], 415)
        for body in ("private", "[]", '{"reference": {}, "candidate": "private"}'):
            status, message = self.request(
                "/api/compare", body, **{"Content-Type": "application/json"}
            )
            self.assertEqual(status, 400)
            self.assertNotIn(b"private", message)
        headers = {"Content-Type": "application/json", "Content-Length": str(LIMIT + 1)}
        self.assertEqual(self.request("/api/compare", b"", **headers)[0], 413)
