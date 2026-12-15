"""Narrow bytecode-pattern controls, no application loading or inference."""

from unittest import TestCase
from analyzer.facts import extract, validate


class ObservationTests(TestCase):
    def test_only_approved_last_string_argument(self):
        block = """  1: ldc #1 // String secret
  3: invokevirtual #4 // Method a/B.q:(Ljava/lang/String;)I
  6: ldc #2 // String approved
  8: invokevirtual #4 // Method a/B.q:(Ljava/lang/String;)I
 11: ldc #2 // String approved
 13: pop
 14: invokevirtual #4 // Method a/B.q:(Ljava/lang/String;)I"""
        self.assertEqual(extract(block, set()), [])
        self.assertEqual(
            extract(block, {"approved"}), [[8, "string_argument", "approved"]]
        )

    def test_jump_over_argument(self):
        block = """  0: ifeq 5
  3: ldc #2 // String approved
  5: invokevirtual #4 // Method a/B.q:(Ljava/lang/String;)I"""
        self.assertFalse(
            any(k == "string_argument" for _, k, _ in extract(block, {"approved"}))
        )

    def test_boolean_inversion_needs_false_target(self):
        block = """  1: bipush 90
  3: if_icmplt 10
  6: iconst_1
  7: goto 11
 10: iconst_0
 11: ireturn"""
        self.assertIn([3, "return_if", "ge:90"], extract(block, set()))
        for broken in (
            block.replace("lt 10", "lt 11"),
            block.replace("goto 11", "goto 7"),
            block.replace("iconst_0", "iconst_1"),
        ):
            self.assertNotIn("return_if", str(extract(broken, set())))

    def test_untrusted_evidence(self):
        for row in (
            [1, "raw", "secret"],
            [1, "constant", "not numeric"],
            [False, "constant", "0"],
            [3, "string_argument", "unbound"],
            [0, "operation", "execute"],
            [3, "return_if", "ge:90 and secret"],
        ):
            with self.assertRaises(ValueError):
                validate({"m": [row]}, {"m": []}, [])
        with self.assertRaises(ValueError):
            validate({"unknown": []}, {"m": []}, [])

    def test_mismatched_array_or_write_is_not_a_fallback(self):
        block = """  0: aload_0
  1: aload_1
  2: iconst_0
  3: aaload
  4: invokestatic #9 // Method java/lang/Integer.valueOf:(Ljava/lang/String;)Ljava/lang/Integer;
  7: putfield #8
 10: goto 24
 13: astore_2
 14: aload_0
 15: aload_1
 16: iconst_1
 17: aaload
 18: invokestatic #9 // Method java/lang/Integer.valueOf:(Ljava/lang/String;)Ljava/lang/Integer;
 21: putfield #8
 24: return
 Exception table:
  0 10 13 Class java/lang/NumberFormatException"""
        self.assertIn(
            [13, "parse_fallback", "index_0:index_1:number_format"],
            extract(block, set()),
        )
        for broken in (
            block.replace("15: aload_1", "15: aload_3"),
            block.replace("21: putfield #8", "21: putfield #9"),
            block.replace("NumberFormatException", "Exception"),
        ):
            self.assertNotIn("parse_fallback", str(extract(broken, set())))

    def test_lookup_requires_real_sites_and_map_signature(self):
        from analyzer.columns import GET, LIST_DESC, MAP_DESC

        rows = {"m": [[116, "indexed_lookup", "24:2:0:4:1:8:58:90"]]}
        sites = [
            dict(caller="m", offset=i, callee=dst)
            for i, dst in [
                (4, "A.a:" + LIST_DESC),
                (24, "A.b:" + LIST_DESC),
                (8, "A.c:" + MAP_DESC),
                (58, GET),
            ]
        ]
        validate(rows, {"m": []}, sites)
        for site in sites:
            with self.assertRaises(ValueError):
                validate(rows, {"m": []}, [s for s in sites if s != site])
        sites[2]["callee"] = "A.c:(Ljava/util/List;)Ljava/util/Map;"
        with self.assertRaises(ValueError):
            validate(rows, {"m": []}, sites)

    def test_ambiguous_sources_and_unverified_projection(self):
        from analyzer.columns import operand_lineage

        rows = {
            "m": [
                [116, "scaled_skip", "abs_x*10:lt:y*9:130"],
                [116, "indexed_lookup", "24:2:0:4:1:8:58:90"],
                [90, "operation", "throw"],
            ]
        }
        sites = [dict(caller="m", offset=8, callee="helper")]
        calls = [
            dict(caller=a, offset=i, callee=b)
            for a, i, b in [
                ("m", 24, "reader"),
                ("reader", 2, "bus"),
                ("reader", 4, "other"),
                ("m", 4, "bus"),
            ]
        ]
        self.assertEqual(operand_lineage(rows, sites, calls, ["bus", "other"]), [])
        rows["helper"] = [[50, "map_projection", "3"]]
        (binding,) = operand_lineage(rows, sites, calls, ["bus", "other"])
        self.assertEqual(binding["x"]["path"], [])
        self.assertEqual(binding["y"]["path"], [3])
        self.assertEqual(binding["y"]["key"], 3)
        rows["helper"].append([51, "map_projection", "1"])
        self.assertEqual(operand_lineage(rows, sites, calls, ["bus", "other"]), [])
