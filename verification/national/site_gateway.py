import json
import os
import http.client
from pathlib import Path
from urllib.parse import urlsplit
from workbench.settings import Settings

if not __debug__:
    raise RuntimeError("verification requires assertions")
os.umask(0o077)
cfg = Settings("dky3-dev", Path("/private"), Path("/state"), os.environ)
g = cfg.gateways[cfg.selection["gateway"]]
m = cfg.models[cfg.selection["llm"]]
assert (
    g["available"]
    and g["url"] == "http://192.168.72.66:18007/mcp"
    and cfg.selection == cfg.defaults
    and cfg.selection["gateway"] == "dky3-trial"
    and m["model"] == "deepseek-v41"
)
url = urlsplit(g["url"])
headers = {
    "Authorization": g["authorization"],
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
}


def req(method, params):
    conn = http.client.HTTPConnection(url.hostname, url.port, timeout=45)
    body = {"jsonrpc": "2.0", "method": method, "params": params}
    if not method.startswith("notifications/"):
        body["id"] = 1
    conn.request("POST", url.path, json.dumps(body), headers)
    res = conn.getresponse()
    if res.getheader("mcp-session-id"):
        headers["Mcp-Session-Id"] = res.getheader("mcp-session-id")
    raw = res.read()
    if res.status == 202:
        return
    assert res.status == 200, res.status
    if raw.startswith((b"event:", b"data:")):
        raw = next(x[5:] for x in raw.splitlines() if x.startswith(b"data:"))
    r = json.loads(raw)
    if "error" in r:
        raise ValueError(r["error"]["code"])
    return r["result"]


init = req(
    "initialize",
    dict(
        protocolVersion="2025-06-18",
        capabilities={},
        clientInfo=dict(name="akg-verified-demo", version="1"),
    ),
)
req("notifications/initialized", {})


def call(name, **args):
    r = req("tools/call", {"name": name, "arguments": args})
    data = r.get("structuredContent") or json.loads(r["content"][0]["text"])
    if r.get("isError"):
        raise ValueError(name, list(data), str(data.get("code", ""))[:70])
    return data


def get(tool, **args):
    r = call(tool, **args)
    if r["status"] not in ("ok", "partial"):
        raise ValueError(tool, r["status"])
    return r["data"]


def directory_get(tool, **args):
    if tool not in {"search_gateway_national_catalog", "search_national_directory"}:
        if tool != "discover_national_measurements" or args:
            raise ValueError("outside directory discovery")
    return get(tool, **args)


get("discover_gateway")
