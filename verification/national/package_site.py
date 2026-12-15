"""Bundle code and fixture inputs only. No SDK, saved audits, drafts or answer key."""

from hashlib import sha256
from pathlib import Path
from tarfile import open as archive

ROOT = Path(__file__).resolve().parents[2]
PATTERNS = """
analyzer/*.py src/akg/*.py src/akg/assets/s07.json workbench/*.py workbench/config/*.json
verification/synthetic.py verification/tool-candidate.json verification/probes/*.py
verification/probes/java/Observe.java verification/probes/java/Recorder.java
verification/goas/evaluation/*.py verification/goas/fixtures/*.properties
verification/goas/source/*.java verification/goas/offline/*.java
verification/goas/sets/*.json verification/goas/functions/*.json
verification/goas/states/approved-codes.txt verification/goas/anchors.txt
verification/national/site_*.py verification/national/prepare_site.py
verification/national/goas.py verification/national/goas_rows.py
verification/national/run-site.sh verification/national/run-compare.sh
verification/national/compare_summary.py tools/build_field.py docs/offline-discovery.md
""".split()


def sources():
    for pattern in PATTERNS:
        files = sorted(ROOT.glob(pattern))
        if not files:
            raise FileNotFoundError(pattern)
        for path in files:
            if path.name == "site_fetch.py" or path.name.startswith("test_"):
                continue
            if not path.is_file() or path.resolve() != path:
                raise ValueError("unexpected source")
            yield path.relative_to(ROOT)


def main():
    out = ROOT / "dist/akg-goas-site.tar.gz"
    out.parent.mkdir(exist_ok=True)
    with archive(out, "w:gz") as bundle:
        for name in sources():
            info = bundle.gettarinfo(str(ROOT / name), str(name))
            info.mode, info.uid, info.gid = 0o644, 0, 0
            info.uname = info.gname = ""
            with (ROOT / name).open("rb") as f:
                bundle.addfile(info, f)
    print(sha256(out.read_bytes()).hexdigest(), out.name)


if __name__ == "__main__":
    main()
