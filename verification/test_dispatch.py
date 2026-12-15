"""Conditional routes across injected readers, checked only on a fixed Java fixture."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile, ZipInfo

from analyzer.discover import identify
from analyzer.dispatch_trace import reconcile
from analyzer.field import collect
from analyzer.inventory import ENV
from analyzer.receive import unpack
from analyzer.sdk_scope import review
from verification.dispatch_fixture import bundle, traces

BUS = "dispatch/Bus.get:"
READ = "dispatch/Feed.read:(I)I"
ENTRY = "dispatch/Deferred.result:(I)I"


class DispatchTests(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = root = Path(tmp.name)
        source = Path(__file__).parent / "java/Deferred.java"
        subprocess.run(
            [
                "javac",
                "-proc:none",
                "-d",
                tmp.name,
                source,
                source.with_name("Layered.java"),
                source.with_name("Witness.java"),
            ],
            env=ENV,
            check=True,
        )

        def jar(name):
            path = root / (name + ".jar")
            with ZipFile(path, "w") as archive:
                entry = "dispatch/" + name + ".class"
                archive.writestr(ZipInfo(entry), (root / entry).read_bytes())
            return path

        cls.app, port, *cls.deps = map(
            jar, ("Deferred", "Bus", "Feed", "First", "Second", "Local", "Unrelated")
        )
        cls.marker = jar("Marker")
        cls.layered, *others = map(jar, ("Layered", "Reader", "Parsed", "Fixed"))
        cls.layers = [*others, cls.marker, *cls.deps]
        cls.raw = collect(cls.app, cls.deps, logic=True)
        cls.sdk = collect(port, [])
        cls.nested = collect(cls.layered, cls.layers, functions=True)
        cls.trace_output = subprocess.check_output(
            ["java", "-cp", tmp.name, "dispatch.Witness"], text=True, env=ENV
        )
        cls.samples = list(traces(root, cls.trace_output))

    def check(self, raw=None):
        raw = raw or self.raw
        return review(
            unpack(raw),
            unpack(self.sdk),
            sha256(raw).hexdigest(),
            sha256(self.sdk).hexdigest(),
            "synthetic",
            ["dispatch/"],
        )

    def test_alternatives_are_not_calls_or_a_runtime_selection(self):
        app = unpack(self.raw)
        original = identify(app, list(unpack(self.sdk)[2]), ["dispatch/"])
        self.assertEqual(original["units"], [])
        self.assertIn("unresolved_dispatch", [g["kind"] for g in original["gaps"]])
        before = deepcopy(app)
        result = review(
            app,
            unpack(self.sdk),
            sha256(self.raw).hexdigest(),
            sha256(self.sdk).hexdigest(),
            "synthetic",
            ["dispatch/"],
        )
        self.assertEqual(app, before)
        self.assertEqual(
            identify(app, list(unpack(self.sdk)[2]), ["dispatch/"]), original
        )
        self.assertIsNone(result["proposal"])
        branch = result["dispatch"]
        self.assertFalse(branch["observed_at_runtime"] or branch["executable"])
        self.assertEqual(branch["anchors"], [BUS + "(I)I", BUS + "(J)I"])
        self.assertEqual(
            branch["entries"],
            [
                dict(
                    entry=ENTRY,
                    interfaces=[READ],
                    conditional_anchors=branch["anchors"],
                    status="unresolved_dispatch",
                )
            ],
        )
        (site,) = branch["interfaces"]
        self.assertEqual(site["declaration"], READ)
        self.assertIsNone(site["selected"])
        self.assertEqual(len(branch["calls"]), 5)
        for call in branch["calls"]:
            idx = call["site"]
            self.assertEqual(call, dict(site=idx, **app[3][idx]))
        self.assertEqual([app[3][i]["callee"] for i in site["sites"]], [READ])
        for item in site["alternatives"]:
            cls = app[1][item["method"].split(".")[0]]
            self.assertEqual(item["class_sha256"], cls["sha256"])
            self.assertEqual(item["artifact_sha256"], app[0][cls["artifact"]]["sha256"])

        # The reference is a closed program, never a user-provided class or path.
        output = subprocess.check_output(
            ["java", "-cp", str(self.root), "dispatch.Run"], text=True, env=ENV
        )
        actual = {}
        for line in output.splitlines():
            name, value, kind = line.split("\t")
            self.assertEqual(value, "14")
            actual[name.replace(".", "/") + ".read:(I)I"] = (
                [] if kind == "none" else [BUS + "(" + kind + ")I"]
            )
        self.assertEqual(len(actual), 3)
        self.assertEqual(
            {alt["method"]: alt["possible_anchors"] for alt in site["alternatives"]},
            actual,
        )
        self.assertNotIn("Unrelated", json.dumps(branch))
        self.assertNotIn("(B)I", json.dumps(branch))

    def test_missing_facts_and_duplicate_class_do_not_silently_supply_a_route(self):
        no_facts = self.check(collect(self.app, self.deps))["dispatch"]
        self.assertFalse(no_facts["implementation_facts"])
        self.assertEqual(no_facts["entries"], [])
        self.assertEqual(no_facts["interfaces"][0]["alternatives"], [])
        duplicate = self.check(
            collect(self.app, [*self.deps, self.deps[1]], enhanced=True)
        )
        self.assertEqual(
            duplicate["application_scan_gaps"][0]["kind"], "duplicate_class"
        )
        self.assertEqual(duplicate["dispatch"]["anchors"], [BUS + "(J)I"])
        without_interface = self.check(collect(self.app, self.deps[1:], enhanced=True))
        self.assertEqual(without_interface["dispatch"]["entries"], [])
        self.assertIsNone(without_interface["proposal"])

    def test_one_candidate_remains_unresolved_and_local_path_has_no_anchor(self):
        interface, live, _, local, _ = self.deps
        only = self.check(collect(self.app, [interface, live], enhanced=True))[
            "dispatch"
        ]
        self.assertEqual(only["anchors"], [BUS + "(I)I"])
        self.assertIsNone(only["interfaces"][0]["selected"])
        cached = self.check(collect(self.app, [interface, local], enhanced=True))[
            "dispatch"
        ]
        self.assertEqual(cached["anchors"], [])
        self.assertEqual(cached["entries"], [])
        self.assertEqual(len(cached["interfaces"][0]["alternatives"]), 1)

    def test_class_file_interface_order_and_generic_marker(self):
        data = unpack(self.raw)
        for impl, expected in [
            ("First", ["dispatch/Feed", "java/io/Serializable"]),
            ("Second", ["dispatch/Marker", "dispatch/Feed"]),
            ("Local", ["dispatch/Feed"]),
        ]:
            method = f"dispatch/{impl}.read:(I)I"
            self.assertEqual(
                [v for _, k, v in data[5][method] if k == "implements"], expected
            )
        self.assertEqual(
            self.check(collect(self.app, [*self.deps, self.marker], enhanced=True))[
                "dispatch"
            ],
            self.check()["dispatch"],
        )

    def test_generic_bridge_recursive_and_nested_interface(self):
        raw = self.nested
        result = self.check(raw)
        self.assertIsNone(result["proposal"])
        routes = result["dispatch"]
        (entry,) = routes["entries"]
        self.assertEqual(
            entry["entry"], "dispatch/Layered.result:(Ljava/lang/String;)I"
        )
        erased = "dispatch/Reader.read:(Ljava/lang/Object;)I"
        self.assertEqual(entry["interfaces"], [READ, erased])
        self.assertEqual(entry["conditional_anchors"], [BUS + "(I)I", BUS + "(J)I"])
        by_decl = {row["declaration"]: row for row in routes["interfaces"]}
        self.assertEqual(len(by_decl[erased]["sites"]), 2)
        bridge = "dispatch/Parsed.read:(Ljava/lang/Object;)I"
        concrete = "dispatch/Parsed.read:(Ljava/lang/String;)I"
        self.assertEqual(
            {
                row["method"]: row["possible_anchors"]
                for row in by_decl[erased]["alternatives"]
            },
            {
                "dispatch/Fixed.read:(Ljava/lang/Object;)I": [],
                bridge: routes["anchors"],
            },
        )
        edges = {(c["caller"], c["callee"]) for c in routes["calls"]}
        self.assertTrue(
            {(bridge, concrete), (concrete, READ), (concrete, erased)} <= edges
        )
        self.assertNotIn("read:(B)", json.dumps(routes))
        outputs = subprocess.check_output(
            ["java", "-cp", str(self.root), "dispatch.LayeredRun"], text=True, env=ENV
        )
        self.assertEqual(
            outputs.splitlines(), ["14\tI", "14\tJ", "14\tnone", "14\tnone", "14\tnone"]
        )
        # The erased implementation alone does not imply a concrete bus reader.
        missing = self.check(collect(self.layered, self.layers[:3], enhanced=True))[
            "dispatch"
        ]
        self.assertFalse(missing["entries"] or missing["anchors"])

    def compare_stack(self, sample, *, nested=False):
        result = self.compare_batch(bundle(sample), nested=nested)
        self.assertFalse(result["executable"] or result["production_verified"])
        self.assertEqual(len(result["events"]), 1)
        return result["events"][sample["event_sha256"]]

    def compare_batch(self, sample, *, nested=False):
        raw = self.nested if nested else self.raw
        return reconcile(
            unpack(raw),
            unpack(self.sdk),
            sha256(raw).hexdigest(),
            sha256(self.sdk).hexdigest(),
            "synthetic",
            sample,
            sha256(json.dumps(sample).encode()).hexdigest(),
        )

    def test_witness_matches_each_recorded_hop_without_selecting_globally(self):
        interpreted = subprocess.check_output(
            ["java", "-Xint", "-cp", str(self.root), "dispatch.Witness"],
            text=True,
            env=ENV,
        )
        self.assertEqual(self.trace_output, interpreted)
        self.assertEqual(
            [len(s["frames"]) for s in self.samples], [4, 3, 0, 5, 6, 0, 0, 0]
        )
        for i, trace in enumerate(self.samples):
            with self.subTest(sample=i):
                result = self.compare_stack(trace, nested=i >= 3)
                expected = {0: "I", 1: "J", 3: "I", 4: "J"}.get(i)
                self.assertNotIn("dispatch/", json.dumps(result))
                if not expected:
                    self.assertEqual(result["gap"], "no_stack_observed")
                    self.assertEqual(result["status"], "inconclusive")
                    self.assertEqual(result["sites"], [])
                    continue
                self.assertEqual(result["status"], "stack_match")
                calls = unpack(self.nested if i >= 3 else self.raw)[3]
                observed = [calls[k] for k in result["sites"]]
                self.assertEqual(observed[-1]["callee"], BUS + "(" + expected + ")I")
                self.assertEqual(len(result["bindings"]), {0: 1, 1: 1, 3: 2, 4: 3}[i])
                self.assertEqual(
                    [(s["caller"], s["offset"]) for s in observed],
                    [(f["method"], f["offset"]) for f in trace["frames"]],
                )
                if i == 4:  # Two distinct occurrences of the same generic bridge.
                    self.assertEqual(result["sites"][1], result["sites"][3])
        self.assertIsNone(self.check()["dispatch"]["interfaces"][0]["selected"])

    def test_wrong_version_spliced_and_missing_frames_never_return_a_partial_path(self):
        sample = self.samples[4]
        frames = sample["frames"]
        other = self.samples[3]["frames"]
        controls = {
            "application_order": dict(artifacts=sample["artifacts"][::-1]),
            "changed_sdk": dict(sdk_artifacts=["0" * 64]),
            "changed_scope": dict(sdk_origin="site_candidate"),
            "overload": dict(anchor=BUS + "(I)I"),
            "unused": dict(anchor=BUS + "(B)I"),
            "lost_bridge": dict(frames=[frames[0], *frames[2:]]),
            "lost_terminal": dict(frames=frames[:-1]),
            "lost_root": dict(frames=frames[1:]),
            "skip_concrete": dict(frames=[*frames[:2], frames[-1]]),
            "different_type": dict(frames=[frames[0], other[-1], *frames[2:]]),
            "swapped_leaf": dict(frames=[*frames[:-1], *other[-2:]]),
            "bad_class": dict(
                frames=[*frames[:-1], dict(frames[-1], class_sha256="0" * 64)]
            ),
            "bad_offset": dict(frames=[dict(frames[0], offset=1), *frames[1:]]),
            "bool_offset": dict(frames=[dict(frames[0], offset=True), *frames[1:]]),
        }
        for key, override in controls.items():
            with self.subTest(key=key):
                result = self.compare_stack(dict(sample, **override), nested=True)
                self.assertEqual(result["status"], "inconclusive")
                self.assertFalse(result["bindings"] or result["sites"])
        with self.assertRaises(ValueError):
            self.compare_stack(dict(sample, frames=frames * 22), nested=True)
        with self.assertRaises(ValueError):
            self.compare_stack(dict(sample, unneeded_args=["private-example"]))

    def test_duplicates_conflicts_and_missing_observations_are_distinct(self):
        one, two, absent = self.samples[:3]
        first = self.compare_batch(bundle(one, one, two))
        self.assertEqual((first["matched"], first["duplicates"]), (2, 1))
        self.assertEqual(first["status"], "stack_match")
        self.assertEqual(
            first["events"], self.compare_batch(bundle(two, one))["events"]
        )
        conflict = dict(two, event_sha256=one["event_sha256"])
        mixed = self.compare_batch(bundle(one, conflict, one, absent, two))
        self.assertEqual((mixed["matched"], mixed["duplicates"]), (1, 1))
        self.assertEqual(mixed["status"], "inconclusive")
        self.assertEqual(
            {e["gap"] for e in mixed["events"].values()},
            {None, "conflicting_observations", "no_stack_observed"},
        )
        self.assertEqual(
            mixed["events"],
            self.compare_batch(bundle(absent, two, conflict, one))["events"],
        )
        nested = self.compare_batch(bundle(*self.samples[3:]), nested=True)
        self.assertEqual(nested["matched"], 2)
        self.assertEqual(len(nested["events"]), 5)
        with self.assertRaises(ValueError):
            self.compare_batch(bundle())
        with self.assertRaises(ValueError):
            self.compare_batch(bundle(*([one] * 257)))
        with self.assertRaises(ValueError):
            self.compare_batch(bundle(dict(one, event_sha256="private-example")))

    def test_trace_cli_checks_independent_transfer_digest_and_minimizes_output(self):
        scan, sdk, case = (
            self.root / n for n in ("app.json", "sdk.json", "trace.json")
        )
        scan.write_bytes(self.raw)
        sdk.write_bytes(self.sdk)
        args = [
            sys.executable,
            "-m",
            "analyzer.dispatch_trace",
            "--package",
            scan,
            "--sha",
            sha256(self.raw).hexdigest(),
            "--sdk-package",
            sdk,
            "--sdk-sha",
            sha256(self.sdk).hexdigest(),
            "--sdk-origin",
            "synthetic",
            "--trace",
            case,
            "--trace-sha",
        ]
        raw = json.dumps(bundle(self.samples[0]))
        for payload, enabled in [
            (raw, True),
            (raw, False),
            ('{"schema":"private-example",' + raw[1:], True),
        ]:
            case.write_text(payload)
            checksum = sha256(case.read_bytes()).hexdigest() if enabled else "0" * 64
            proc = subprocess.run([*args, checksum], capture_output=True, text=True)
            self.assertNotIn("private-example", proc.stderr + proc.stdout)
            if enabled and payload == raw:
                self.assertEqual(proc.returncode, 0)
                self.assertEqual(
                    json.loads(proc.stdout), self.compare_batch(bundle(self.samples[0]))
                )
            else:
                self.assertEqual(proc.returncode, 2)
                self.assertFalse(proc.stdout)

    def test_cli_keeps_conditional_signatures_out_of_explicit_input(self):
        app = self.root / "app.json"
        sdk = self.root / "sdk.json"
        app.write_bytes(self.raw)
        sdk.write_bytes(self.sdk)
        args = [
            sys.executable,
            "-m",
            "analyzer.sdk_scope",
            "--package",
            app,
            "--sha",
            sha256(self.raw).hexdigest(),
            "--sdk-package",
            sdk,
            "--sdk-sha",
            sha256(self.sdk).hexdigest(),
            "--sdk-origin",
            "synthetic",
        ]
        result = subprocess.run(args, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(
            json.loads(result.stdout)["dispatch"], self.check()["dispatch"]
        )
        result = subprocess.run([*args, "--signatures"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
