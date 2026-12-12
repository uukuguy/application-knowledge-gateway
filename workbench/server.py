"""Loopback-only AKG research UI. No file browser, persistent store or gateway access."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path

from akg.compare import compare
from akg.knowledge import card
from verification.synthetic import classify

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "workbench/static"
ASSETS = {
    "/": ("index.html", "text/html"),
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
    def log_message(self, *args):
        # Requests and reports can contain sensitive values.
        pass

    def allowed(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == host and self.headers.get("Origin") in (
            None, "http://" + host,
        )

    def send(self, status, payload, mime="application/json"):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=True).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", (
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'none'"
        ))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if not self.allowed():
            return self.send(403, {"error": "local_only"})
        if self.path == "/api/workspace":
            return self.send(200, workspace())
        if self.path not in ASSETS:
            return self.send(404, {"error": "not_found"})
        name, mime = ASSETS[self.path]
        self.send(200, (STATIC / name).read_bytes(), mime)

    def do_POST(self):
        if not self.allowed():
            return self.send(403, {"error": "local_only"})
        if self.path != "/api/compare":
            return self.send(404, {"error": "not_found"})
        if self.headers.get_content_type() != "application/json":
            return self.send(415, {"error": "json_required"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= LIMIT:
                return self.send(413, {"error": "size_limit"})
            data = json.loads(self.rfile.read(size).decode("utf-8"))
            result = compare(data["reference"], data["candidate"])
        except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
            return self.send(400, {"error": "invalid_snapshot"})
        self.send(200, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18789)
    with ThreadingHTTPServer(("127.0.0.1", parser.parse_args().port), Workbench) as server:
        print(f"AKG 工作台  http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
