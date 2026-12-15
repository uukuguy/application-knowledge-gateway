"""Independent offline SDK selection controls. The target classes must never run."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from analyzer.discover import identify
from analyzer.field import collect
from analyzer.receive import unpack
from analyzer.review import revision
from analyzer.sdk_scope import review

ONE = "wire/P.p:(I)I"
TWO = "wire/P.p:(J)I"
WRITE = "wire/P.commit:(I)Z"


class SDKScopeTests(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = root = Path(tmp.name)
        source = root / "Opaque.java"
        source.write_text("""package wire;
        interface P {
            int p(int value);
            int p(long value);
            int p(byte value);
            boolean commit(int value);
            void set(int k);
            default int concrete() { return 9; }
            static int other() { return 1; }
        }
        final class Reader {
            int a(P api) { return api.p(1) + api.p(3); }
            int b(P api) { return api.p(1L); }
            int ignored(P api) { return api.p((byte)1); }
        }
        public class Opaque {
            static { if (System.nanoTime() != 0) throw new AssertionError(); }
            public int x(Reader r, P p) { return r.a(p) + r.b(p); }
            public int y(Reader r, P p) { return r.b(p); }
            public boolean w(P p) { return p.commit(1); }
            public int z(P p) { p.set(2); return p.concrete() + P.other(); }
        }""")
        subprocess.run(["javac", "-proc:none", "-d", tmp.name, source], check=True)

        def jar(name):
            path = root / (name + ".jar")
            with ZipFile(path, "w") as archive:
                entry = "wire/" + name + ".class"
                archive.write(root / entry, entry)
            return path

        cls.raw = collect(jar("Opaque"), [jar("Reader")])
        cls.sdk = collect(jar("P"), [])
        cls.sha = sha256(cls.raw).hexdigest()
        cls.sdk_sha = sha256(cls.sdk).hexdigest()

    def check(self, selected=None, application=None, sdk=None):
        return review(
            application or unpack(self.raw),
            sdk or unpack(self.sdk),
            self.sha,
            self.sdk_sha,
            "synthetic",
            ["wire/"],
            selected,
        )

    def test_two_overloads_and_unconfirmed_write(self):
        report = self.check([ONE, WRITE])
        rows = {row["signature"]: row for row in report["rows"]}
        self.assertEqual(len(rows[ONE]["sites"]), 2)
        self.assertEqual(len({s["offset"] for s in rows[ONE]["sites"]}), 2)
        self.assertEqual(rows["wire/P.p:(B)I"]["reason"], "unreached")
        self.assertEqual(rows["wire/P.concrete:()I"]["reason"], "concrete_method")
        self.assertEqual(rows["wire/P.other:()I"]["reason"], "not_public_instance")
        self.assertEqual(rows["wire/P.set:(I)V"]["reason"], "void_result")
        self.assertEqual(rows[WRITE]["reason"], "review_required")
        for field in (
            "production_verified",
            "read_semantics_verified",
            "executable",
            "source_called",
        ):
            self.assertIs(report[field], False)
        self.assertEqual(report["proposal"]["anchors"], sorted([ONE, TWO, WRITE]))
        explicit = identify(unpack(self.raw), [ONE, TWO, WRITE], ["wire/"])
        explicit["package_sha256"] = self.sha
        self.assertEqual(report["proposal"]["report"], revision(explicit))
        for side in ("proposal", "selection"):
            self.assertEqual(report[side]["gaps"], [])
        self.assertEqual(report["difference"]["omitted"], [TWO])
        self.assertEqual(
            report["difference"]["lost_entries"],
            ["wire/Opaque.y:(Lwire/Reader;Lwire/P;)I"],
        )
        self.assertEqual(
            report["difference"]["partial"],
            [{"entry": "wire/Opaque.x:(Lwire/Reader;Lwire/P;)I", "missing": [TWO]}],
        )

    def test_declaration_mismatch_and_unknown_selection(self):
        sdk = unpack(self.sdk)
        del sdk[2][TWO]
        result = self.check([TWO], sdk=sdk)
        self.assertIn(TWO, result["difference"]["additional"])
        row = next(r for r in result["rows"] if r["signature"] == TWO)
        self.assertEqual(row["reason"], "missing_sdk_signature")
        self.assertNotIn(TWO, result["proposal"]["anchors"])
        with self.assertRaises(ValueError):
            self.check(["wire/P.p"])

    def test_duplicate_and_shadowed_owner(self):
        sdk = unpack(self.sdk)
        app = unpack(self.raw)
        app[1]["wire/P"] = dict(artifact=1, sha256="f" * 64)
        result = self.check(application=app)
        self.assertIsNone(result["proposal"])
        self.assertEqual(
            {r["reason"] for r in result["rows"]}, {"application_sdk_conflict"}
        )
        app[1]["wire/P"]["sha256"] = sdk[1]["wire/P"]["sha256"]
        app[2].update(sdk[2])
        self.assertEqual(self.check(application=app)["proposal"]["entries"], 3)
        ambiguous = unpack(collect(self.root / "P.jar", [self.root / "P.jar"]))
        result = self.check(sdk=ambiguous)
        self.assertEqual(result["sdk_scan_gaps"][0]["kind"], "duplicate_class")
        self.assertIsNone(result["proposal"])
        self.assertEqual({r["reason"] for r in result["rows"]}, {"duplicate_sdk_class"})

    def test_external_prefix_cannot_hide_an_absent_owner(self):
        app = unpack(self.raw)
        app[3].append(
            dict(
                caller="wire/Opaque.y:(Lwire/Reader;Lwire/P;)I",
                callee="wire/Absent.get:()I",
                offset=51,
            )
        )
        result = self.check(application=app)
        self.assertFalse(result["proposal"]["gaps"])
        row = next(r for r in result["rows"] if r["reason"] == "outside_sdk")
        self.assertEqual(row["signature"], "wire/Absent.get:()I")
        self.assertTrue(row["sites"][0]["reachable"])
        self.assertIsNone(row["sdk_artifact"])
        self.assertNotIn(row["signature"], result["proposal"]["anchors"])

    def test_reordered_observations_and_unrelated_sdk(self):
        app = deepcopy(unpack(self.raw))
        app[3].reverse()
        self.assertEqual(self.check(application=app)["rows"], self.check()["rows"])
        sdk = unpack(collect(self.root / "Opaque.jar", []))
        result = self.check(sdk=sdk)
        self.assertEqual({r["reason"] for r in result["rows"]}, {"outside_sdk"})
        self.assertEqual(len(result["rows"]), 3)
        self.assertFalse(
            any(site["reachable"] for row in result["rows"] for site in row["sites"])
        )
        self.assertIsNone(result["proposal"])

    def test_offline_cli_checks_both_transfers_without_jdk_or_site_packages(self):
        app, sdk = self.root / "a.json", self.root / "b.json"
        app.write_bytes(self.raw)
        sdk.write_bytes(self.sdk)
        command = [
            sys.executable,
            "-I",
            "-S",
            "-c",
            "import sys; sys.path.insert(0,sys.argv.pop(1)); from analyzer.sdk_scope import main; sys.exit(main())",
            str(Path(__file__).resolve().parents[1]),
            "--package",
            str(app),
            "--sdk-package",
            str(sdk),
            "--sdk-origin",
            "synthetic",
        ]

        def run(sha, sdk_sha, *flags):
            return subprocess.run(
                command + ["--sha", sha, "--sdk-sha", sdk_sha, *flags],
                capture_output=True,
                text=True,
                env={"PATH": ""},
            )

        result = run(self.sha, self.sdk_sha)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["proposal"]["entries"], 3)
        result = run(self.sha, self.sdk_sha, "--signatures")
        self.assertEqual(result.stdout.splitlines(), sorted([ONE, TWO, WRITE]))
        for sha, sdk_sha in ((self.sha, self.sha), (self.sdk_sha, self.sdk_sha)):
            result = run(sha, sdk_sha)
            self.assertEqual(result.returncode, 2)
            self.assertIn("checksum mismatch", result.stderr)
            self.assertEqual(result.stdout, "")
