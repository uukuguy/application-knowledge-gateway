"""Compile only checked-in synthetic source. No JAR, path, profile or class from MCP."""

from base64 import b64encode
from copy import copy, deepcopy
from hashlib import sha256
import os
from pathlib import Path
import secrets
import subprocess
from zipfile import ZipFile, ZipInfo

from akg.knowledge import digest
from workbench.recovery import structure
from verification.goas.evaluation import functions, sets, state_eval, function_inputs
from verification.goas.evaluation.state_inputs import codes, contracts
from verification.goas.evaluation.verify import MODULES, ROOT
from .guard import check

JAVA = Path(__file__).with_name("java")
ENTRIES = {
    name.split(".")[1].split(":")[0]: name
    for name in (*functions.ENTRIES, *state_eval.ENTRIES, sets.ENTRY)
}
STUBS = ("MeasDataRequest", "DevMeasureHis", "JSONObject")


def tool(args, payload=b"", timeout=45):
    # Do not pass SDK credentials, JVM flags, CLASSPATH or the request in argv.
    result = subprocess.run(
        args,
        input=payload,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        env={
            k: os.environ[k]
            for k in ("PATH", "JAVA_HOME", "LANG", "LC_ALL")
            if k in os.environ
        },
    )
    if result.returncode:
        raise ValueError("fixture tool failed: " + str(args[0]))
    return result.stdout


def compile_java(out, sources, release):
    out.mkdir(exist_ok=True)
    tool(
        [
            "javac",
            "--release",
            str(release),
            "-proc:none",
            "-g:none",
            "-encoding",
            "UTF-8",
            "-classpath",
            out,
            "-d",
            out,
            *sources,
        ]
    )


def encoded(s):
    return b64encode(s.encode()).decode("ascii")


def key(salt, value):
    return sha256(salt + str(value).encode()).hexdigest()


THRESHOLD_CHANGES = {
    "strict": "10 > rating * 9L",
    "reverse": "10 < rating * 9L",
    "higher": "10 >= rating * 11L",
}


PREDICATE_CHANGES = {**THRESHOLD_CHANGES, "doubled": "20 >= rating * 18L"}


DECISION_CHANGES = {k: state_eval.VARIANTS[k][1:] for k in ("bound", "priority")}
DECISION_CHANGES["swapped"] = (
    state_eval.VARIANTS["priority"][1],
    state_eval.VARIANTS["priority"][1]
    .replace("margin < 0", "imbalance < 0")
    .replace("abs(imbalance)", "abs(margin)"),
)


RENDERERS = {"colon": ":", "semicolon": ";", "unknown": "|"}


def target_sources():
    return [ROOT / "offline" / (x + ".java") for x in STUBS] + [
        ROOT / "source" / (x + ".java") for x in MODULES.values()
    ]


def compile_target(folder, sources):
    plain = folder / "plain"
    compile_java(plain, sources, 8)
    paths = {}
    for module, owner in MODULES.items():
        paths[module] = path = folder / ("goas-" + module + ".jar")
        name = "goas/" + owner + ".class"
        with ZipFile(path, "x") as jar:
            jar.writestr(ZipInfo(name), (plain / name).read_bytes())
    return plain, paths


class Fixture:
    def __init__(
        self, folder, *, threshold_change=None, decision_change=None, renderer=None
    ):
        self.observed = folder / "observed"
        sources = target_sources()
        check(
            sum(x is not None for x in (threshold_change, decision_change, renderer))
            <= 1,
            "only one synthetic control at a time",
        )
        if decision_change is not None:
            check(
                decision_change in DECISION_CHANGES,
                "unknown synthetic decision control",
            )
            original = ROOT / "source" / "Rules.java"
            before, after = DECISION_CHANGES[decision_change]
            text = original.read_text()
            check(text.count(before) == 1, "ambiguous synthetic decision")
            variant = folder / "Rules.java"
            with variant.open("x") as stream:
                stream.write(text.replace(before, after))
            sources[sources.index(original)] = variant
        if threshold_change is not None or renderer is not None:
            original = ROOT / "source" / "Analysis.java"
            if renderer is not None:
                check(renderer in RENDERERS, "unknown synthetic renderer")
                before = 'map(r -> r[0]).collect(Collectors.joining(","))'
                after = before.replace('","', f'"{RENDERERS[renderer]}"')
            else:
                check(
                    threshold_change in PREDICATE_CHANGES,
                    "unknown synthetic threshold control",
                )
                before = "10 >= rating * 9L"
                after = PREDICATE_CHANGES[threshold_change]
            text = original.read_text()
            check(text.count(before) == 1, "ambiguous synthetic analysis control")
            variant = folder / "Analysis.java"
            with variant.open("x") as stream:
                stream.write(text.replace(before, after))
            sources[sources.index(original)] = variant
        probes = [JAVA / "Observe.java", JAVA / "Recorder.java"]
        self.plain, self.paths = compile_target(folder, sources)
        self.root = folder
        self.bind(7)
        compile_java(self.plain, probes, 25)
        tool(
            [
                "java",
                "-Xmx96m",
                "-cp",
                self.plain,
                "fixture.probe.Observe",
                self.plain,
                self.observed,
            ]
        )
        self.classes = {k: c["sha256"] for k, c in self.report["classes"].items()}
        self.instrumentation = digest(
            [sha256(p.read_bytes()).hexdigest() for p in probes]
        )
        self.binaries = {
            str(p.relative_to(folder)): sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*.class"))
        }
        for cls, h in self.classes.items():
            check(
                self.binaries["plain/" + cls + ".class"] == h,
                "class and scan do not match",
            )

    def bind(self, version):
        self.report, self.program = sets.scan(
            self.root,
            self.paths,
            functions=version == 6,
            codes=codes() if version == 7 else None,
        )
        self.version = version
        self.located = deepcopy(self.program)
        # Locations are excluded from structural IR identity. Restore only those on
        # the matching return tree from the same verified static report.
        for u in self.located["units"]:
            for clause in u["logic"]["clauses"]:
                if clause["kind"] not in ("return", "helper"):
                    continue
                root = self.report["returns"][clause["source"]["method"]]["root"]
                check(structure(root) == clause["value"], "unmatched return structure")
                clause["value"] = root
        self.catalog, self.inputs = {
            5: sets.contracts,
            6: function_inputs.contracts,
            7: contracts,
        }[version]()
        self.revision = digest(self.report)
        check(
            {u["entry"] for u in self.report["units"]} == set(ENTRIES.values()),
            "unexpected fixture units",
        )

    def for_version(self, version):
        if self.version == version:
            return self
        other = copy(self)
        other.bind(version)
        check(
            self.report["classes"] == other.report["classes"]
            and self.report["artifacts"] == other.report["artifacts"],
            "different fixture builds",
        )
        return other

    def _classpath(self, trace):
        return [self.observed, self.plain] if trace else [self.plain]

    def invoke(self, name, inputs, args=(), *, trace=True):
        check(
            name in ENTRIES and set(inputs) <= set(state_eval.FIXTURE),
            "unrecognized fixture operation",
        )
        check(
            all(
                isinstance(v, str) and len(v.encode()) <= 16384 for v in inputs.values()
            ),
            "fixture input bounds: up to 16384 UTF-8 bytes per value, reduce LIMIT",
        )
        check(
            len(args) == (3 if name == "channels" else 1 if name == "circuits" else 0),
            "invalid arity",
        )
        check(
            self.binaries
            == {
                str(p.relative_to(self.root)): sha256(p.read_bytes()).hexdigest()
                for p in sorted(self.root.rglob("*.class"))
            },
            "changed fixture",
        )
        salt = secrets.token_bytes(32)
        params = [name] + [str(a) if type(a) is int else encoded(a) for a in args]
        body = [b64encode(salt).decode("ascii"), "\t".join(params)]
        body.extend(k + "\t" + encoded(v) for k, v in sorted(inputs.items()))
        folders = self._classpath(trace)
        data = tool(
            [
                "java",
                "-Xmx64m",
                "-XX:-UsePerfData",
                "-cp",
                os.pathsep.join(map(str, folders)),
                "fixture.probe.Recorder",
            ],
            ("\n".join(body) + "\n").encode("ascii"),
            timeout=8,
        )
        check(len(data) < 4_000_000, "trace over budget")
        result = [line.split("\t") for line in data.decode("ascii").splitlines()]
        check(result and result[-1][0] in {"done", "error"}, "incomplete observation")
        return result, salt
