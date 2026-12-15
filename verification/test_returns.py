"""Non-executing controls for scoped value expressions and portable validation."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from analyzer.discover import identify
from analyzer.field import collect, encode
from analyzer.receive import unpack
from analyzer.returns import extract, walk
from analyzer.semantic import contextual_data
from verification.goas.evaluation.verify import compile_to


class ReturnTests(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        src = folder / "Case.java"
        src.write_text("""package f;
        public class Case {
            static { if (System.nanoTime() != 0) throw new AssertionError(); }
            static String bus(String key) { return "sensitive value"; }
            static int abs(int x) { return x; }
            public int a() {
                String[] r = bus("allowed").split(",", -1);
                return Integer.parseInt(!r[0].isEmpty() ? r[0] : r[1]) - Math.abs(b());
            }
            public int b() { return Integer.parseInt(bus("private-key")); }
            public int c(int n) { return abs(n) + Integer.parseInt(bus("secret")); }
            public int d(long ignored, int v) { return v > 7 ? b() : -v; }
            public int e() {
                try { return Integer.parseInt(bus("restricted")); }
                catch (NumberFormatException x) { return 0; }
            }
            public int g(int n) { int t = b(); while (n-- > 0) t++; return t; }
            public String h() { return bus("secret").isEmpty() ? "NO" : "YES"; }
            public void print() { a(); b(); }
        }""")
        compile_to(folder, [src])
        jar = folder / "demo.jar"
        with ZipFile(jar, "w") as z:
            z.write(folder / "f/Case.class", "f/Case.class")
        cls.anchor = "f/Case.bus:(Ljava/lang/String;)Ljava/lang/String;"
        cls.raw = collect(jar, [], keys={"allowed"}, logic=True)
        cls.snapshot = unpack(cls.raw)
        cls.report = identify(cls.snapshot, [cls.anchor])

    def test_true_branch_static_references_and_opaque_strings(self):
        data = self.report["returns"]
        root = data["f/Case.a:()I"]["root"]
        left, right = root["children"][0]["children"]
        cond, yes, no = left["children"][0]["children"]
        self.assertEqual(cond["op"], "is_empty")
        self.assertEqual([v["children"][1]["value"] for v in [yes, no]], [1, 0])
        self.assertEqual(right["op"], "abs")
        target = right["children"][0]
        self.assertEqual(self.report["units"][target["unit"]]["entry"], "f/Case.b:()I")
        self.assertEqual(
            self.report["calls"][target["site"]]["callee"], target["callee"]
        )
        self.assertNotIn(self.anchor, data)
        self.assertIn(b"allowed", self.raw)
        for key in (
            "sensitive value",
            "private-key",
            "secret",
            "YES",
            "NO",
            "restricted",
        ):
            self.assertNotIn(key.encode(), self.raw)
        self.assertNotIn(
            "f/Case",
            json.dumps(contextual_data(self.report, "", True)).replace(self.anchor, ""),
        )

    def test_no_name_based_library_or_wrong_long_slot(self):
        data = self.report["returns"]
        first = data["f/Case.c:(I)I"]["root"]["children"][0]["children"][0]
        self.assertEqual(
            (first["op"], first["callee"]), ("static_call", "f/Case.abs:(I)I")
        )
        params = [
            n["value"]
            for n in walk(data["f/Case.d:(JI)I"]["root"])
            if n["op"] == "parameter"
        ]
        self.assertEqual(params, [1, 1])
        self.assertEqual(data["f/Case.e:()I"]["gap"], "exception_handler")
        self.assertIn(data["f/Case.g:(I)I"]["gap"], ("unsupported", "cycle"))
        self.assertEqual(extract("  0: goto 0", "A.a:()I", True, {})["gap"], "cycle")

    def test_expansion_limit(self):
        code = "  0: iconst_1\n  1: istore_0\n"
        for i in range(2, 38, 4):
            code += f"  {i}: iload_0\n  {i + 1}: iload_0\n  {i + 2}: imul\n  {i + 3}: istore_0\n"
        code += "  38: iload_0\n  39: ireturn\n"
        self.assertEqual(extract(code, "A.a:()I", True, {})["gap"], "budget")

    def test_reject_inconsistent_even_if_rehashed(self):
        payload = json.loads(self.raw)["payload"]
        for change in (
            lambda a: a.update(value="private"),
            lambda a: a.update(offset=True),
            lambda a: a.update(op="unknown_node"),
            lambda a: a["children"][0].update(children=[]),
            lambda a: a["children"][0]["children"][1].update(offset=0),
            lambda a: a["children"][0]["children"][1].update(op="parse_int"),
            lambda a: a["children"][0]["children"][1].update(callee=self.anchor),
        ):
            altered = deepcopy(payload)
            change(altered["returns"]["f/Case.a:()I"]["root"])
            with self.assertRaises(ValueError):
                unpack(
                    encode(
                        dict(
                            payload=altered, sha256=sha256(encode(altered)).hexdigest()
                        )
                    )
                )
