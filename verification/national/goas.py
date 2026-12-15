"""Compile the unchanged GOAS target twice. Never run site classes in the scanner."""

from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copytree
from verification.probes.fixture import ROOT, MODULES, Fixture, tool, check
from verification.probes.discovery_run import run_all
from verification.probes.discovery_stage import stage, attach_boundaries


class SiteFixture(Fixture):
    def _classpath(self, trace):
        # The recorder keeps the existing synthetic rows. Resolve only the API
        # and request/JSON classes from the verified site dependencies.
        return [*self.deps, *([self.observed] if trace else []), self.runtime]


def verify_build(env, out, site):
    site.mkdir()
    sdk, dependency = env.deps
    tool(
        [
            "javac",
            "--release",
            "8",
            "-proc:none",
            "-g:none",
            "-encoding",
            "UTF-8",
            "-classpath",
            os.pathsep.join(map(str, (sdk, dependency))),
            "-d",
            site,
            *(ROOT / "source" / (owner + ".java") for owner in MODULES.values()),
        ]
    )
    for owner in MODULES.values():
        name = "goas/" + owner + ".class"
        check(
            (env.plain / name).read_bytes() == (site / name).read_bytes(),
            "SDK changed bytecode for " + owner,
        )
    hashes = {
        p.name: sha256(p.read_bytes()).hexdigest()
        for p in (sdk, dependency, *env.paths.values())
    }
    evidence = out / "national-build.json"
    evidence.write_text(json.dumps(hashes, sort_keys=True))
    for jar in env.paths.values():
        (out / jar.name).write_bytes(jar.read_bytes())
    print("matching GOAS classes", len(MODULES), env.revision, flush=True)


def dependencies(folder):
    for key, pin in (("SDK", "SDK_JAR_SHA"), ("FASTJSON", "FASTJSON_SHA")):
        data = Path(os.environ[key]).read_bytes()
        check(
            sha256(data).hexdigest() == os.environ[pin],
            "site dependency digest mismatch",
        )
        path = folder / (key + ".jar")
        path.write_bytes(data)
        yield path


def main():
    os.umask(0o077)
    base = Path(os.environ["BASELINE"]).resolve(strict=True)
    out = Path(os.environ["OUT"]).resolve()
    check(not out.is_relative_to(ROOT.parents[1]), "use a private external directory")
    out.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        deps = list(dependencies(folder))
        fixture = folder / "fixture"
        fixture.mkdir()
        env = SiteFixture(fixture)
        env.deps = deps
        # Do not put the synthetic API stubs on the national JVM classpath.
        env.runtime = folder / "runtime"
        for package in ("fixture", "goas"):
            copytree(env.plain / package, env.runtime / package)
        verify_build(env, out, folder / "site")
        raw = (env.root / "states.json").read_bytes()
        check(raw == (base / "scan.json").read_bytes(), "application scan differs")
        for name in ("static", "supplement", "pairs", "boundaries", "adjudication"):
            file = name + ".json"
            (out / file).write_bytes((base / file).read_bytes())
        results = run_all(env, out, True, compare_to=base)
        # Keep the original three-pass draft revision. Add the two operator
        # reviews separately, just as the local-dev baseline was installed.
        raw, audits, *reviews, boundaries = results
        initial = {name: audits[name] for name in ("static", "supplement", "pairs")}
        print(stage(env, out, raw, initial, *reviews, None))
        print(attach_boundaries(out / "stage", env.report, audits, boundaries))


if __name__ == "__main__":
    main()
