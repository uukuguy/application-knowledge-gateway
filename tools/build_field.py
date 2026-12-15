"""Assemble only the field-side standard-library collector."""

from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo

root = Path(__file__).resolve().parents[1]
target = root / "dist/akg-scan.pyz"
target.parent.mkdir(exist_ok=True)
with ZipFile(target, "w") as out:
    out.writestr(ZipInfo("__main__.py"), "from analyzer.field import main\nmain()\n")
    out.writestr(ZipInfo("analyzer/__init__.py"), "")
    for name in (
        "field",
        "calls",
        "inventory",
        "facts",
        "columns",
        "returns",
        "queries",
        "iterables",
        "bootstrap",
        "pipelines",
        "states",
        "ordered_rows",
    ):
        path = f"analyzer/{name}.py"
        out.writestr(ZipInfo(path), (root / path).read_bytes())
files = {
    target.name: target.read_bytes(),
    "README.md": (root / "docs/offline-discovery.md").read_bytes(),
}
checksums = "".join(
    f"{sha256(data).hexdigest()}  {name}\n" for name, data in files.items()
)
bundle = target.with_suffix(".zip")
with ZipFile(bundle, "w") as out:
    for name, data in files.items():
        out.writestr(ZipInfo(name), data)
    out.writestr(ZipInfo("SHA256SUMS"), checksums)
print(target, bundle)
