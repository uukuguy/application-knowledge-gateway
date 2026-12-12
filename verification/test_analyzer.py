"""Compile a synthetic Java example outside the runtime package."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile
import subprocess

from analyzer.calls import scan
from analyzer.candidate import propose
from verification.tool_example import build


class CallSiteTests(TestCase):
    def test_chain_overload_and_decoy(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(
                [
                    "javac",
                    "-proc:none",
                    "-d",
                    tmp,
                    str(Path(__file__).parent / "java/Example.java"),
                ],
                check=True,
            )
            jar = root / "sample.jar"
            with ZipFile(jar, "w") as archive:
                for item in sorted(root.rglob("*.class")):
                    archive.write(item, item.relative_to(root))
                archive.writestr("BOOT-INF/lib/dependency.jar", b"omitted")
            anchor = "fixture/Bus.query:(Ljava/lang/String;)Ljava/lang/String;"
            report = scan(jar, anchor)
            self.assertEqual(
                [row["caller"].split(".")[1].split(":")[0] for row in report["calls"]],
                ["rows", "load", "list"],
            )
            self.assertEqual([r["wrapper_depth"] for r in report["calls"]], [0, 1, 2])
            self.assertEqual(len(report["skipped_entries"]), 1)
            self.assertFalse(report["executable"])
            self.assertNotIn("fixture-only", str(report))
            self.assertEqual(len(scan(jar, anchor, 0)["calls"]), 1)
            self.assertEqual(scan(jar, "fixture/Bus.query:(J)I")["calls"], [])

    def test_candidate_from_explicit_path(self):
        proposal = build()
        self.assertFalse(proposal["executable"])
        tool = proposal["tool"]
        line = tool["lineage"]
        self.assertEqual([site["wrapper_depth"] for site in line["calls"]], [2, 1, 0])
        self.assertEqual(line["calls"][-1]["callee"], line["anchor"])
        self.assertNotIn("fixture-only", str(proposal))
        report = {
            **line,
            "schema": "akg.calls/1",
            "coverage": "static_candidates_only",
            "skipped_entries": [],
        }
        entry = line["calls"][0]["caller"]
        for calls in ([], line["calls"][:-1], line["calls"] + line["calls"][:1]):
            with self.assertRaises(ValueError):
                propose({**report, "calls": calls}, entry, "fixture", "read")

    def test_bad_anchor(self):
        with self.assertRaises(ValueError):
            scan(Path("absent.jar"), "query")
