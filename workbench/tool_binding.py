"""Entry point for an isolated Data Gateway. Never resolves a user-supplied target."""

from importlib.resources import files
import json
from .tool_runtime import run


def load(name):
    return json.loads(files(__package__).joinpath(name).read_bytes())


def preview():
    data = load("preview.json")
    return dict(
        result=run(data["plan"], data["batch"]),
        revision=data["revision"],
        synthetic=True,
        production_authorized=False,
    )


def bind(_host, document):
    expected = load("gateway.json")
    if any(document.get(k) != v for k, v in expected.items()):
        raise ValueError("preview registration mismatch")
    return {expected["tools"][0]["execution"]["target"]: preview}
