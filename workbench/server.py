"""AKG workbench. Local development or authenticated intranet development."""

import argparse
import base64
import hmac
import os
import ssl
import sqlite3
from urllib.parse import urlsplit
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path

from akg.compare import compare
from akg.knowledge import card
from verification.synthetic import classify
from .drafts import (
    Conflict,
    Drafts,
    InvalidDraft,
    simulate,
    validate,
    validate_candidate,
)
from .settings import Settings
from .graph import build_graph, sample_document
from .explore import GraphReader
from .probe import probe

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "workbench/static"
ASSETS = {
    "/": ("index.html", "text/html"),
    "/graph.js": ("graph.js", "text/javascript"),
    "/graph.css": ("graph.css", "text/css"),
    "/studio.js": ("studio.js", "text/javascript"),
    "/studio.css": ("studio.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/grid.svg": ("grid.svg", "image/svg+xml"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
}
LIMIT = 2 * 1024 * 1024


def fixture(name):
    return json.loads((ROOT / "verification" / name).read_text(encoding="utf-8"))


def workspace():
    reference = fixture("reference.json")
    partial = {**fixture("changed.json"), "complete": False}
    return {
        "unit": card(),
        "reference": reference,
        "samples": {
            "changed": fixture("changed.json"),
            "derived": classify(fixture("input.json")),
            "partial": partial,
        },
    }


class Workbench(BaseHTTPRequestHandler):
    timeout = 15

    def log_message(self, *args):
        # Requests and reports can contain sensitive values.
        pass

    def allowed(self):
        origin = getattr(
            self.server, "origin", f"http://127.0.0.1:{self.server.server_port}"
        )
        if self.headers.get("Host") != urlsplit(origin).netloc or self.headers.get(
            "Origin"
        ) not in (None, origin):
            self.send(403, {"error": "wrong_origin"})
            return False
        auth = getattr(self.server, "auth", None)
        if auth and self.path != "/health/ready":
            if not hmac.compare_digest(
                self.headers.get("Authorization", "").encode(), auth
            ):
                self.send(401, {"error": "authentication_required"})
                return False
        return True

    def send(self, status, payload, mime="application/json"):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=True).encode()
        self.send_response(status)
        if status == 401:
            self.send_header("WWW-Authenticate", 'Basic realm="AKG"')
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            (
                "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
                "base-uri 'none'; form-action 'none'"
            ),
        )
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if not self.allowed():
            return
        if self.path == "/health/ready":
            settings = self.server.settings
            return self.send(
                200,
                {
                    "status": "ready",
                    "environment": settings.environment,
                    "release": settings.release,
                },
            )
        if self.path == "/api/settings":
            return self.send(200, self.server.settings.public())
        if self.path == "/api/workspace":
            return self.send(200, workspace())
        if self.path == "/api/tool-example":
            return self.send(200, sample_document())
        if self.path in ("/api/graph", "/api/drafts") or self.path.startswith(
            "/api/drafts/"
        ):
            try:
                store = self.server.drafts
                if self.path == "/api/graph":
                    return self.send(200, build_graph(store.documents()))
                if self.path == "/api/drafts":
                    return self.send(200, store.list())
                result = store.get(self.path.removeprefix("/api/drafts/"))
                if result:
                    return self.send(200, result)
            except (OSError, sqlite3.Error, ValueError):
                return self.send(500, {"error": "storage_unavailable"})
        if self.path not in ASSETS:
            return self.send(404, {"error": "not_found"})
        name, mime = ASSETS[self.path]
        self.send(200, (STATIC / name).read_bytes(), mime)

    def do_POST(self):
        if not self.allowed():
            return
        if self.path not in {
            "/api/graph/view",
            "/api/compare",
            "/api/settings",
            "/api/probe",
            "/api/drafts",
            "/api/simulate",
            "/api/validate",
            "/api/tool-candidate",
        }:
            return self.send(404, {"error": "not_found"})
        if self.headers.get_content_type() != "application/json":
            return self.send(415, {"error": "json_required"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= LIMIT:
                return self.send(413, {"error": "size_limit"})
            data = json.loads(self.rfile.read(size).decode("utf-8"))
            if self.path == "/api/graph/view":
                result = self.server.graph_reader.read(data)
            elif self.path == "/api/drafts":
                result = self.server.drafts.save(data)
            elif self.path == "/api/tool-candidate":
                validate_candidate(data)
                result = data["tool"]
            elif self.path == "/api/validate":
                validate(data)
                result = {"executable": False}
            elif self.path == "/api/simulate":
                result = simulate(data)
            elif self.path == "/api/settings":
                self.server.settings.save(data)
                result = self.server.settings.public()
            elif self.path == "/api/probe":
                if set(data) != {"kind", "id"}:
                    raise ValueError("Unexpected probe parameters")
                target = self.server.settings.target(data["kind"], data["id"])
                result = probe(data["kind"], target)
            else:
                result = compare(data["reference"], data["candidate"])
        except InvalidDraft as error:
            return self.send(400, {"error": "invalid_draft", "message": str(error)})
        except Conflict:
            return self.send(409, {"error": "draft_changed"})
        except (OSError, sqlite3.Error):
            return self.send(500, {"error": "storage_unavailable"})
        except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
            return self.send(
                400,
                {
                    "error": "invalid_graph_view"
                    if self.path == "/api/graph/view"
                    else "invalid_snapshot"
                    if self.path == "/api/compare"
                    else "invalid_draft"
                    if self.path in ("/api/drafts", "/api/simulate", "/api/validate")
                    else "invalid_settings"
                },
            )
        self.send(200, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18789)
    port = parser.parse_args().port
    env = os.environ.get("AKG_ENV", "local-dev")
    default = Path(os.environ.get("AKG_DIR", Path.home() / ".config" / "akg" / env))
    private = Path(os.environ.get("AKG_PRIVATE_DIR", default / "private"))
    state = Path(os.environ.get("AKG_STATE_DIR", default / "state"))
    settings = Settings(env, private, state, os.environ)
    host = "0.0.0.0" if settings.container else "127.0.0.1"
    with ThreadingHTTPServer((host, port), Workbench) as server:
        server.settings = settings
        server.drafts = Drafts(state / env)
        server.graph_reader = GraphReader(server.drafts)
        if env == "dky3-dev":
            password = private / "password"
            if password.is_symlink() or password.stat().st_mode & 0o077:
                raise ValueError("Expected a private password file")
            value = password.read_bytes().strip()
            if len(value) < 20:
                raise ValueError("Missing dky3-dev password")
            server.auth = b"Basic " + base64.b64encode(b"akg:" + value)
            server.origin = "https://" + os.environ["AKG_AUTHORITY"]
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(private / "server.crt", private / "server.key")
            server.socket = tls.wrap_socket(
                server.socket, server_side=True, do_handshake_on_connect=False
            )
        else:
            server.origin = "http://127.0.0.1:" + os.environ.get(
                "AKG_PUBLIC_PORT", str(port)
            )
        print(f"AKG {env}  {server.origin}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
