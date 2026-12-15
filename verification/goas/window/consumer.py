"""Private single-receipt MCP observation. No application jars or SDK classpath."""

import asyncio
import json
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parent


async def observe(args):
    if args:
        raise ValueError
    record = json.loads((root / "observation.json").read_bytes())
    body = json.dumps(record) + "\n"
    result = subprocess.run(
        ["java", "-cp", "independent:client.jar", "trial.Standalone"],
        input=body,
        text=True,
        cwd=root,
        capture_output=True,
        timeout=15,
        check=True,
    )
    return json.loads(result.stdout)


if __name__ == "__main__":
    sys.path.insert(0, str(root))
    from provider import serve

    asyncio.run(serve(observe))
