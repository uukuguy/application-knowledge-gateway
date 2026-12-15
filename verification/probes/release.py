"""Pin the local wheel by content, even when an upstream build reuses its version."""

import argparse
from hashlib import sha256
from importlib.metadata import distribution
from pathlib import Path
import json
import os
from tempfile import NamedTemporaryFile
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile


def pin(wheel, cache=None):
    payload = wheel.read_bytes()
    target = (cache or wheel.parent) / sha256(payload).hexdigest() / wheel.name
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.parent.is_symlink() or target.is_symlink():
        raise ValueError("invalid wheel cache destination")
    if not target.exists():
        with NamedTemporaryFile(dir=target.parent, delete=False) as out:
            out.write(payload)
        os.replace(out.name, target)
    if target.is_symlink() or target.read_bytes() != payload:
        raise ValueError("wheel content changed")
    return target


def installed(package, expected):
    release = distribution(package)
    origin = urlsplit(json.loads(release.read_text("direct_url.json"))["url"])
    source = Path(unquote(origin.path))
    if not (
        release.version == expected
        and origin.scheme == "file"
        and not origin.netloc
        and source.suffix == ".whl"
        and source.parent.name == sha256(source.read_bytes()).hexdigest()
    ):
        raise ValueError("expected a content-pinned backend wheel")
    files = {
        str(p): sha256(p.read_binary()).hexdigest()
        for p in release.files or ()
        if p.suffix == ".py"
    }
    with ZipFile(source) as archive:
        expected_files = {
            p: sha256(archive.read(p)).hexdigest()
            for p in archive.namelist()
            if p.endswith(".py")
        }
    if not files or files != expected_files:
        raise ValueError("installed backend differs from its wheel")
    return source.parent.name, files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args()
    try:
        print(pin(args.wheel, args.cache))
    except (OSError, ValueError):
        parser.error("cannot pin the requested backend wheel")
