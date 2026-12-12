"""Bounded metadata checks against registered services. Never submit a prompt or tool call."""

from http.client import HTTPConnection, HTTPSConnection, HTTPException
import json
from urllib.parse import urlsplit


def probe(kind, target):
    if not target["available"]:
        return {"ok": False, "reason": "unconfigured"}
    url = urlsplit(target["url"])
    client = (HTTPSConnection if url.scheme == "https" else HTTPConnection)(
        url.hostname, url.port, timeout=5
    )
    headers = {"Accept": "application/json"}
    if target["authorization"]:
        headers["Authorization"] = target["authorization"]
    try:
        if kind == "gateway":
            headers.update(
                {
                    "Accept": "application/json, text/event-stream",
                    "Content-Type": "application/json",
                }
            )
            body = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "akg-workbench", "version": "0.1.0"},
                },
            }
            client.request("POST", url.path, json.dumps(body), headers)
        else:
            client.request("GET", url.path.rstrip("/") + "/models", headers=headers)
        response = client.getresponse()
        if response.status != 200:
            return {"ok": False, "reason": "http", "status": response.status}
        raw = response.read(512 * 1024 + 1)
        if len(raw) > 512 * 1024:
            return {"ok": False, "reason": "protocol"}
        if response.headers.get_content_type() == "text/event-stream":
            raw = next(
                line[5:] for line in raw.splitlines() if line.startswith(b"data:")
            )
        value = json.loads(raw)
        if kind == "gateway":
            if value["id"] == 1 and value["result"]["protocolVersion"]:
                return {"ok": True, "reason": "initialized"}
        elif isinstance(value["data"], list):
            found = any(row.get("id") == target["model"] for row in value["data"])
            return {"ok": found, "reason": "listed" if found else "not_listed"}
    except (OSError, HTTPException):
        return {"ok": False, "reason": "network"}
    except (
        KeyError,
        StopIteration,
        TypeError,
        ValueError,
        AttributeError,
        RecursionError,
    ):
        pass
    finally:
        client.close()
    return {"ok": False, "reason": "protocol"}
