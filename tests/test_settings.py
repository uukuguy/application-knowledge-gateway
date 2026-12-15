"""Both presets, private projections and API selection without external traffic."""

from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from unittest.mock import patch

from workbench.probe import probe
from workbench.server import Workbench
from workbench.settings import Settings


class SettingsTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def config(self, env="local-dev", **values):
        return Settings(env, self.root, self.root / "state", values)

    def private(self, name, doc):
        path = self.root / name
        path.write_text(json.dumps(doc))
        path.chmod(0o600)

    def test_presets_and_persistence(self):
        local = self.config()
        self.assertEqual(
            local.defaults,
            {"gateway": "local-integration", "llm": "commercial-deepseek-flash"},
        )
        self.assertEqual(len(local.models), 9)
        self.assertEqual(len(local.gateways), 5)
        self.assertFalse(local.models[local.defaults["llm"]]["available"])
        local.save({"gateway": "synthetic", "llm": "intranet-glm53-8014"})
        self.assertEqual(self.config().selection, local.selection)
        remote = self.config("dky3-dev")
        self.assertEqual(
            remote.selection,
            {"gateway": "dky3-trial", "llm": "intranet-deepseek-v41-8015"},
        )
        self.assertEqual(
            remote.gateways["dky3-trial"]["url"], "http://192.168.72.66:18007/mcp"
        )
        model = remote.models[remote.defaults["llm"]]
        self.assertEqual(model["url"], "http://192.168.72.69:8015/v1")
        self.assertEqual(model["model"], "deepseek-v41")
        self.assertEqual(model["context_policy"]["context_window_tokens"], 1048576)
        self.assertEqual(
            remote.models["intranet-qwen4-35b-a3b-8016"]["request_options"][
                "chat_template_kwargs"
            ]["reasoning_effort"],
            "off",
        )
        with self.assertRaises(ValueError):
            local.save({"gateway": "unknown", "llm": "local-qwen4-35b-a3b"})
        self.assertEqual(self.config().selection, local.selection)

    def test_private_files_and_projection(self):
        conn = {
            "transport": "streamable-http",
            "url": "http://127.0.0.1:18001/mcp",
            "headers": {"Authorization": "Bearer secret-test"},
        }
        self.private("connection.json", conn)
        self.assertEqual(self.config().selection["gateway"], "configured")
        self.private(
            "instances.json",
            {
                "schema": "capstone-gateway-seeds/1",
                "selected_id": "test",
                "entries": [{"id": "test", "label": "Test", "connection": conn}],
            },
        )
        self.private("llm.json", {"DEEPSEEK_API_KEY": "secret-key"})
        cfg = self.config(
            AKG_CONTAINER="1", CAPSTONE_LOCAL_QWEN_BASE_URL="http://elsewhere:19090/v1"
        )
        self.assertEqual(cfg.selection["gateway"], "test")
        self.assertEqual(
            cfg.target("gateway", "test")["url"],
            "http://host.docker.internal:18001/mcp",
        )
        self.assertFalse(cfg.models["local-qwen4-35b-a3b"]["available"])
        self.assertTrue(cfg.models["commercial-deepseek-flash"]["available"])
        self.assertNotIn("secret", json.dumps(cfg.public()))
        (self.root / "instances.json").chmod(0o644)
        with self.assertRaises(ValueError):
            self.config()

    def test_metadata_only(self):
        cfg = self.config(DEEPSEEK_API_KEY="secret")
        with patch("workbench.probe.HTTPSConnection") as factory:
            client = factory.return_value
            response = client.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"data":[{"id":"deepseek-flash"}]}'
            result = probe("llm", cfg.target("llm", cfg.defaults["llm"]))
            self.assertTrue(result["ok"])
            self.assertEqual(client.request.call_args.args, ("GET", "/v1/models"))
            response.status = 302
            self.assertFalse(probe("llm", cfg.target("llm", cfg.defaults["llm"]))["ok"])

    def test_api_rejects_arbitrary_targets_and_cross_origin(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Workbench)
        server.settings = self.config()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        Thread(target=server.serve_forever, daemon=True).start()

        def post(path, doc, **headers):
            client = HTTPConnection(*server.server_address, timeout=3)
            try:
                client.request(
                    "POST",
                    path,
                    json.dumps(doc),
                    {"Content-Type": "application/json", **headers},
                )
                response = client.getresponse()
                return response.status, json.loads(response.read())
            finally:
                client.close()

        pair = {"gateway": "development", "llm": "intranet-glm53-8014"}
        self.assertEqual(
            post("/api/settings", pair, Origin="https://other.example")[0], 403
        )
        self.assertEqual(post("/api/settings", pair)[1]["selection"], pair)
        self.assertEqual(
            post(
                "/api/probe",
                {"kind": "llm", "id": pair["llm"], "url": "http://example.org"},
            )[0],
            400,
        )
        self.assertEqual(
            post("/api/probe", {"kind": "gateway", "id": "unknown"})[0], 400
        )
        self.assertEqual(post("/api/settings", pair, Host="other.example")[0], 403)
        self.assertEqual(post("/api/settings", pair, Origin=f"http://127.0.0.1:{server.server_port}")[0], 200)
