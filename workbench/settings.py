"""Workspace-scoped service choices. Only the explicit public projection goes to the UI."""

from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from urllib.parse import urlsplit

CONFIG = Path(__file__).parent / "config"
PRESETS = {"local-dev": "local", "dky3-dev": "intranet"}
LOCAL_QWEN = {
    f"http://{host}:{port}/v1"
    for host in ("127.0.0.1", "host.docker.internal")
    for port in (19090, 19091)
}


def read_json(path, private=False):
    if private and (path.is_symlink() or path.stat().st_mode & 0o077):
        raise ValueError(f"Expected private 0600 file: {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def check_url(url):
    parsed = urlsplit(url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.query
        or parsed.fragment
        or any(c.isspace() for c in url)
    ):
        raise ValueError("Invalid service URL")
    return url


def gateways(directory):
    seeds = directory / "instances.json"
    single = directory / "connection.json"
    if seeds.exists():
        doc = read_json(seeds, True)
    elif single.exists():
        item = read_json(single, True)
        doc = {
            "schema": "capstone-gateway-seeds/1",
            "selected_id": "configured",
            "entries": [
                {
                    "id": "configured",
                    "label": item.get("name", "已配置网关"),
                    "connection": item,
                }
            ],
        }
    else:
        doc = read_json(CONFIG / "gateways.json")
    if doc["schema"] != "capstone-gateway-seeds/1":
        raise ValueError("Invalid gateway catalog")
    entries = {}
    for row in doc["entries"]:
        key, conn = row["id"], row["connection"]
        if not key or key in entries or conn["transport"] != "streamable-http":
            raise ValueError("Invalid gateway entry")
        token = conn.get("headers", {}).get("Authorization", "")
        entries[key] = {
            "id": key,
            "label": row["label"],
            "url": check_url(conn["url"]),
            "authorization": token,
            "available": bool(token),
        }
    return entries, doc.get("selected_id")


def models(doc, env):
    if doc["schema"] != "capstone-workbench-llm-profiles/1":
        raise ValueError("Invalid model catalog")
    result = {}
    for p in doc["profiles"]:
        key = p["id"]
        if not key or key in result:
            raise ValueError("Invalid model id")
        model = p.get("model") or env.get(p.get("model_env", ""), "")
        url = p.get("base_url") or env.get(p.get("base_url_env", ""), "")
        if p["provider"] == "deepseek":
            url = "https://api.deepseek.com/v1"
        if p.get("request_policy") == "llama-server" and url not in LOCAL_QWEN:
            url = ""
        if url:
            check_url(url)
        secret = env.get(p.get("credential_env", ""), "")
        execution = {
            k: v
            for k, v in p.items()
            if k not in {"label", "icon", "title_request_options"}
        }
        identity = {"profile": execution, "model": model, "base_url": url}
        revision = sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
        result[key] = {
            **p,
            "model": model,
            "url": url,
            "profile_revision": revision,
            "authorization": "Bearer " + secret if secret else "",
            "available": bool(
                model and url and (not p.get("credential_env") or secret)
            ),
        }
    return result


class Settings:
    def __init__(self, environment, private, state, env):
        self.environment = environment
        preset = PRESETS[environment]
        self.lock = Lock()
        self.path = state / (environment + ".json")
        self.container = env.get("AKG_CONTAINER") == "1"
        self.release = env.get("AKG_RELEASE", "source")
        source = private / "llm.json"
        if source.exists():
            env = {**read_json(source, True), **env}
        doc = read_json(CONFIG / "workbench-llm-profiles.json")
        self.models = models(doc, env)
        self.gateways, selected = gateways(private)
        if environment == "dky3-dev" and "dky3-trial" in self.gateways:
            selected = "dky3-trial"
        self.defaults = {"gateway": selected, "llm": doc["defaults"][preset]}
        self._validate(self.defaults)
        self.selection = (
            read_json(self.path, True) if self.path.exists() else self.defaults.copy()
        )
        self._validate(self.selection)

    def _validate(self, pair):
        if (
            not isinstance(pair, dict)
            or set(pair) != {"gateway", "llm"}
            or not all(isinstance(v, str) for v in pair.values())
            or pair["gateway"] not in self.gateways
            or pair["llm"] not in self.models
        ):
            raise ValueError("Unknown service selection")

    def save(self, pair):
        self._validate(pair)
        with self.lock:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with NamedTemporaryFile(mode="w", dir=self.path.parent, delete=False) as f:
                json.dump(pair, f)
            os.replace(f.name, self.path)
            self.selection = pair.copy()

    def public(self):
        keys = (
            "id",
            "label",
            "url",
            "available",
            "model",
            "provider",
            "icon",
            "context_policy",
            "profile_revision",
            "network",
        )

        def project(rows):
            return [{k: row[k] for k in keys if k in row} for row in rows.values()]

        return {
            "environment": self.environment,
            "release": self.release,
            "defaults": self.defaults,
            "selection": self.selection,
            "gateways": project(self.gateways),
            "models": project(self.models),
        }

    def target(self, kind, key):
        row = {"gateway": self.gateways, "llm": self.models}[kind][key]
        url = row["url"]
        if self.container:
            url = url.replace("http://127.0.0.1:", "http://host.docker.internal:", 1)
        return {**row, "url": url}
