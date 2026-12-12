"""Compile a synthetic Java example outside the runtime package."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile
import subprocess

from analyzer.calls import scan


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

    def test_bad_anchor(self):
        with self.assertRaises(ValueError):
            scan(Path("absent.jar"), "query")
