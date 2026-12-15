"""Exercise the loopback workbench using only the checked-in synthetic inventories."""

from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from akg.knowledge import card
from workbench.drafts import Drafts
from workbench.explore import GraphReader
from workbench.server import ASSETS, LIMIT, Workbench


class WorkbenchTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Workbench)
        cls.server.settings = SimpleNamespace(environment="local-dev")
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

    def test_deployment_title(self):
        for environment in ("local-dev", "dky3-dev"):
            with self.subTest(environment=environment), patch.object(
                self.server.settings, "environment", environment
            ):
                page = self.request("/")[1].decode()
                self.assertIn(f"<title>应用知识网关 · {environment}</title>", page)

    def test_assets_and_boundaries(self):
        for path in ASSETS:
            with self.subTest(path=path):
                status, body = self.request(path)
                self.assertEqual(status, 200)
                self.assertTrue(body)
        for path in (
            "/../README.md",
            "/.git/config",
            "/server.py",
            "/verification/input.json",
        ):
            self.assertEqual(self.request(path)[0], 404)
        self.assertEqual(self.request("/", Host="example.org")[0], 403)
        self.assertEqual(
            self.request("/api/compare", "{}", Origin="https://example.org")[0], 403
        )

    def test_results(self):
        status, payload = self.request("/api/workspace")
        self.assertEqual(status, 200)
        workspace = json.loads(payload)
        self.assertEqual(workspace["unit"], card())
        cases = {
            "changed": "different",
            "derived": "sample_match",
            "partial": "inconclusive",
        }
        for name, expected in cases.items():
            pair = dict(
                reference=workspace["reference"], candidate=workspace["samples"][name]
            )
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

    def test_draft_roundtrip_and_unsaved_simulation(self):
        headers = {"Content-Type": "application/json"}
        with TemporaryDirectory() as directory:
            self.server.drafts = Drafts(Path(directory))
            self.addCleanup(delattr, self.server, "drafts")
            doc = {"knowledge": card()["knowledge"], "rules": []}
            payload = {"id": None, "revision": None, "document": doc}
            self.assertEqual(
                self.request("/api/validate", json.dumps(doc), **headers)[0], 200
            )
            status, body = self.request("/api/drafts", json.dumps(payload), **headers)
            self.assertEqual(status, 200)
            path = "/api/drafts/" + json.loads(body)["id"]
            saved = json.loads(self.request(path)[1])
            self.assertEqual(saved["document"], doc)
            self.assertEqual(len(json.loads(self.request("/api/drafts")[1])), 1)
            self.assertEqual(self.request("/api/drafts/unknown")[0], 404)
            doc["rules"].append(
                {
                    "name": "合成",
                    "conditions": [{"field": "x", "op": "eq", "value": "1"}],
                    "decision": "include",
                    "source": "demo",
                }
            )
            request = {
                "document": doc,
                "cases": [{"input": {"x": 1}, "expected": "include"}],
            }
            status, body = self.request("/api/simulate", json.dumps(request), **headers)
            result = json.loads(body)
            self.assertEqual(status, 200)
            self.assertFalse(result["executable"])
            self.assertTrue(result["results"][0]["passed"])
            self.assertEqual(json.loads(self.request(path)[1]), saved)
            saved["document"] = doc
            for expected in (200, 409):
                self.assertEqual(
                    self.request("/api/drafts", json.dumps(saved), **headers)[0],
                    expected,
                )
            doc["knowledge"]["mode"] = "execute"
            for route, data in (
                ("drafts", saved),
                ("simulate", request),
                ("validate", doc),
            ):
                self.assertEqual(
                    self.request("/api/" + route, json.dumps(data), **headers)[0], 400
                )
            self.assertEqual(
                json.loads(self.request("/api/workspace")[1])["unit"], card()
            )

    def test_scoped_graph_http(self):
        with TemporaryDirectory() as directory:
            self.server.graph_reader = GraphReader(Drafts(Path(directory)))
            self.addCleanup(delattr, self.server, "graph_reader")
            headers = {"Content-Type": "application/json"}
            status, body = self.request(
                "/api/graph/view", '{"mode":"focus"}', **headers
            )
            self.assertEqual(status, 200)
            self.assertEqual(len(json.loads(body)["nodes"]), 3)
            status, data = self.request("/api/graph/view", '{"mode":"operators"}', **headers)
            self.assertEqual(status, 200)
            review = json.loads(data)
            self.assertEqual(review["schema"], "akg.operator-review/1")
            self.assertEqual(review["operators"], 0)
            self.assertFalse(review["published"] or review["executable"])
            self.assertEqual(
                self.request("/api/graph/view", '{"mode":"execute"}', **headers)[0], 400
            )
            self.assertEqual(
                self.request(
                    "/api/graph/view", "{}", Origin="https://example.org", **headers
                )[0],
                403,
            )

    def test_graph_and_candidate_import_are_read_only(self):
        headers = {"Content-Type": "application/json"}
        with TemporaryDirectory() as directory:
            self.server.drafts = Drafts(Path(directory))
            self.addCleanup(delattr, self.server, "drafts")
            status, raw = self.request("/api/tool-example")
            self.assertEqual(status, 200)
            doc = json.loads(raw)
            tool = doc["logic_ir"]["tools"][0]
            proposal = {
                "schema": "akg.tool-candidate/1",
                "executable": False,
                "tool": tool,
            }
            status, raw = self.request(
                "/api/tool-candidate", json.dumps(proposal), **headers
            )
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw), tool)
            proposal["executable"] = True
            self.assertEqual(
                self.request("/api/tool-candidate", json.dumps(proposal), **headers)[0],
                400,
            )
            self.assertEqual(self.server.drafts.list(), [])
            for size in (9, 10):
                status, raw = self.request("/api/graph")
                self.assertEqual(status, 200)
                g = json.loads(raw)
                self.assertEqual(len(g["nodes"]), size)
                self.assertFalse(g["executable"])
                if size == 9:
                    self.server.drafts.save(
                        {"id": None, "revision": None, "document": doc}
                    )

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

    def test_static_assets_csp_hygiene(self):
        static_dir = Path(__file__).resolve().parents[1] / "workbench" / "static"
        index_text = (static_dir / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("style=", index_text)
        self.assertNotIn("onclick=", index_text)
        self.assertNotIn("onchange=", index_text)
        self.assertNotIn("<script>", index_text)
        for js_file in static_dir.glob("*.js"):
            content = js_file.read_text(encoding="utf-8")
            self.assertNotIn("confirm(", content, msg=f"Native confirm() found in {js_file.name}")
            self.assertNotIn("style=", content, msg=f"Inline style= found in {js_file.name}")
