"""Read only the requested machine's Capstone service configuration."""

import argparse
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

KEYS = {
    "DEEPSEEK_API_KEY",
    "OPENAI_MODEL",
    "OPENAI_BASE_URL",
    "OPENAI_API_KEY",
    "CAPSTONE_LOCAL_QWEN_BASE_URL",
}


def install(path, value):
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        json.dump(value, f, ensure_ascii=False)
    os.replace(f.name, path)


def selected_env(path):
    values = {}
    for line in path.read_text().splitlines():
        name, sep, value = line.strip().partition("=")
        if sep and name in KEYS:
            value = value.strip()
            if value[:1] in {"'", '"'} and value[-1:] == value[:1]:
                value = value[1:-1]
            if value and "${" not in value:
                values[name] = value
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--gateway-dir", type=Path)
    parser.add_argument("--llm-env", type=Path)
    args = parser.parse_args()
    root = args.destination
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    if args.gateway_dir:
        for name in ("instances.json", "connection.json"):
            source = args.gateway_dir / name
            if source.exists():
                if source.is_symlink() or source.stat().st_mode & 0o077:
                    raise SystemExit("Expected private gateway seed file")
                if name == "connection.json" and (root / "instances.json").exists():
                    raise SystemExit(
                        "Existing instances.json takes precedence over connection.json"
                    )
                install(root / name, json.loads(source.read_text()))
                print("Imported gateway configuration", name)
                break
        else:
            raise SystemExit("Gateway configuration missing")
    if args.llm_env:
        values = selected_env(args.llm_env)
        if not values:
            raise SystemExit("No model settings found")
        install(root / "llm.json", values)
        print("Imported model settings", sorted(values))


if __name__ == "__main__":
    main()
