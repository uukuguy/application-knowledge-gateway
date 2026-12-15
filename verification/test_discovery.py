"""Offline discovery controls. No application execution or model/network access."""

import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from analyzer.discover import discover

ANCHOR = "fixture/Bus.query:(Ljava/lang/String;)Ljava/lang/String;"


class DiscoveryTests(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name)
        source = root / "Other.java"
        source.write_text("""package fixture;
        public class Other {
            public String a(Access x) { return b(x); }
            private String b(Access x) { return x.rows(); }
            public String c(Access x) { return x.ignored(); }
            public String decoy() { return "fixture/Bus.query:(Ljava/lang/String;)Ljava/lang/String;"; }
            static { if (System.nanoTime()!=0) throw new AssertionError(); }
        }""")
        subprocess.run(
            [
                "javac",
                "-proc:none",
                "-d",
                tmp.name,
                Path(__file__).parent / "java/Example.java",
                source,
            ],
            check=True,
        )

        def make(name, *classes):
            path = root / (name + ".jar")
            with ZipFile(path, "w") as jar:
                for item in classes:
                    entry = "fixture/" + item + ".class"
                    jar.write(root / entry, entry)
            return path

        cls.app = make("app", "Example")
        cls.lib = make("lib", "Access", "Bus")
        cls.same = make("same", "Access")
        cls.all = make("all", "Example", "Access", "Bus")
        cls.other = make("renamed", "Other")

    def test_split_and_repack(self):
        split = discover(self.app, [self.lib], [ANCHOR])
        packed = discover(self.all, [], [ANCHOR])
        self.assertEqual(split["calls"], packed["calls"])
        self.assertEqual(split["units"], packed["units"])
        self.assertEqual(split["gaps"], [])
        self.assertFalse(split["executable"])
        self.assertEqual(
            sorted(c["wrapper_depth"][ANCHOR] for c in split["calls"]), [0, 1, 2]
        )
        self.assertEqual(len(split["units"]), 1)
        self.assertEqual(
            split["units"][0]["entry"],
            "fixture/Example.list:(Lfixture/Access;)Ljava/lang/String;",
        )
        for c in split["calls"]:
            cls = split["classes"][c["caller"].split(".")[0]]
            self.assertEqual(len(cls["sha256"]), 64)
            self.assertEqual(len(split["artifacts"][cls["artifact"]]["sha256"]), 64)
            self.assertGreaterEqual(c["offset"], 0)
        self.assertNotIn("fixture-only", json.dumps(split))

    def test_no_silent_choice(self):
        for deps, gap in [
            ([], "missing_class"),
            ([self.lib, self.same], "duplicate_class"),
            ([self.same, self.lib], "duplicate_class"),
        ]:
            result = discover(self.app, deps, [ANCHOR])
            self.assertIn(gap, [g["kind"] for g in result["gaps"]])
            self.assertEqual(result["units"], [])
            self.assertEqual(result["calls"], [])

    def test_opaque_names_and_wrong_signature(self):
        result = discover(self.other, [self.lib], [ANCHOR])
        self.assertEqual(
            [u["entry"] for u in result["units"]],
            ["fixture/Other.a:(Lfixture/Access;)Ljava/lang/String;"],
        )
        self.assertEqual(len(result["calls"]), 3)
        self.assertEqual(
            discover(self.other, [self.lib], ["fixture/Bus.query:(J)I"])["units"], []
        )
        with self.assertRaises(ValueError):
            discover(self.app, [], ["fixture/Bus.query:(Q)V"])


class TransferTests(TestCase):
    def test_transfer_integrity(self):
        from hashlib import sha256
        from analyzer.field import encode, SCHEMA
        from analyzer.receive import unpack

        payload = dict(
            schema=SCHEMA,
            executable=False,
            artifacts=[dict(id=0, name="a.jar", sha256="0" * 64)],
            methods={},
            classes={},
            sites=[],
            gaps=[],
        )

        def pack():
            return encode(
                dict(payload=payload, sha256=sha256(encode(payload)).hexdigest())
            )

        raw = pack()
        unpack(raw, sha256(raw).hexdigest())
        with self.assertRaises(ValueError):
            unpack(raw, "1" * 64)
        with self.assertRaises(ValueError):
            unpack(raw.replace(b"a.jar", b"b.jar"))
        payload["executable"] = True
        with self.assertRaises(ValueError):
            unpack(pack())
        payload["executable"] = False
        payload["sites"] = [dict(caller="missing.a:()V", callee="x.y:()V", offset=1)]
        with self.assertRaises(ValueError):
            unpack(pack())

    def test_ambiguous_import_refused(self):
        from analyzer.store import save

        with TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                save(
                    dict(units=[{}], gaps=[dict(kind="duplicate_class")]),
                    Path(tmp),
                    "test",
                )
            self.assertFalse((Path(tmp) / "drafts.sqlite3").exists())

    def test_anchor_boundary_and_multiple_paths(self):
        from analyzer.discover import identify
        from analyzer.review import packet, retrieve
        from analyzer.store import save
        from workbench.drafts import Drafts
        from akg.knowledge import digest

        root = "test/App.a:()I"
        read = "test/App.b:()I"
        anchor = "test/Port.read:()I"
        second = "test/Port.other:()I"
        artifacts = [dict(id=0, name="app.jar", sha256="0" * 64)]
        classes = {
            "test/App": dict(artifact=0, sha256="1" * 64),
            "test/Port": dict(artifact=0, sha256="2" * 64),
        }
        methods = {
            root: ["public"],
            read: ["private"],
            anchor: ["public"],
            second: ["public"],
        }
        sites = [
            dict(caller=a, callee=b, offset=i)
            for i, (a, b) in enumerate(
                [(root, read), (read, anchor), (read, anchor), (anchor, second)]
            )
        ]
        snapshot = (artifacts, classes, methods, sites, [])
        report = identify(snapshot, [anchor])
        self.assertEqual(len(report["calls"]), 3)
        self.assertEqual(report["units"][0]["site_ids"], [0, 1, 2])
        self.assertIn(
            "anchor_not_reached",
            [g["kind"] for g in identify(snapshot, [anchor, second])["gaps"]],
        )
        note = dict(title="合成操作", question="如何取数？", site_ids=[0])
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            ref = packet(report)["report"]
            with self.assertRaises(ValueError):
                save(
                    report,
                    directory,
                    "example",
                    dict(report=ref, notes={root: dict(note, site_ids=[3])}),
                )
            with self.assertRaises(ValueError):
                save(
                    report, directory, "example", dict(report="old", notes={root: note})
                )
            save(report, directory, "example", dict(report=ref, notes={root: note}))
            self.assertEqual(retrieve(directory, ref), report)
            doc = list(Drafts(directory).documents())[0][1]
            self.assertIn("合成操作", doc["knowledge"]["title"])
            self.assertEqual(len(doc["logic_ir"]["tools"]), 2)
            self.assertEqual(doc["logic_ir"]["rules"], [])
            classes["test/App"]["sha256"] = "3" * 64
            self.assertNotEqual(ref, digest(report))
            save(report, directory, "example")
            self.assertEqual(len(Drafts(directory).list()), 2)
