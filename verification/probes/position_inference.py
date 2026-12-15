"""Prepare a masked, two-object contrast without any field contract, manual or target name."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer import contextual as ctx, grounding, position_evidence, semantic
from analyzer.field import encode
from .field_trials import collect, REFERENCES
from .fixture import JAVA, ROOT
from .guard import check
from .local_fields import selector


def inputs(report, profile, windows, outputs):
    raw = json.loads((ROOT / "catalog.json").read_text())
    for obj in raw["object_types"]:
        # The API contains a known alias. Remove it in both arms of this experiment.
        obj.pop("aliases", None)
    shape = selector(profile)
    catalog = ctx.project_catalog(raw)

    # These are two independent reference schemas, not a declaration of reader positions.
    def table(term, names, primary):
        return dict(
            term=term,
            fields=[catalog[term]["fields"].index(n) for n in names],
            primary=primary,
        )

    tables = [
        table("rating", ["设备标识", "额定容量"], 0),
        table("line", ["电压等级", "标识"], 1),
    ]
    cases = {}
    # Each pair declares which of the two reference values goes in each table.
    # No business name or application column is present in the observation matrix.
    for name, choices in {
        "first": [(0, 3), (0, 3)],
        "second": [(3, 0), (3, 0)],
        "tie": [(3, 3), (0, 3)],
        "drift": [(0, 3), (3, 0)],
    }.items():
        groups = {}

        def token(value):
            return groups.setdefault(value, len(groups))

        batches = []
        for observed, response, ref, (left, right) in zip(
            windows, outputs, REFERENCES, choices, strict=True
        ):
            actual = [[token(x) for x in row[:2]] for row in observed.observed]
            refs = [
                [[token(r[1]), token(r[left])] for r in ref],
                [[token(r[right]), token(r[1])] for r in reversed(ref)],
            ]
            checks = []
            for mark, argument, result in response:
                check(mark == "=", "missing Java output")
                checks.append(
                    dict(
                        input=token(argument),
                        outputs=[token(x) for x in result.split(",")] if result else [],
                    )
                )
            batches.append(dict(observed=actual, references=refs, checks=checks))
        cases[name] = dict(
            schema=position_evidence.SCHEMA,
            source="synthetic",
            report=digest(report),
            package=report["package_sha256"],
            catalog=digest(raw),
            reader=shape["reader"],
            observer=sha256((JAVA / "ReadColumns.java").read_bytes()).hexdigest(),
            tables=tables,
            batches=batches,
            executable=False,
            production_verified=False,
        )
    return raw, cases


def prepare(folder, out):
    report, profile, _, windows, outputs = collect(folder)
    raw, cases = inputs(report, profile, windows, outputs)
    checks = {}
    for name, proof in dict(baseline=None, **cases).items():
        data = semantic.contextual_data(report, "", True)
        blocked = name in ("tie", "drift")
        if proof:
            try:
                position_evidence.attach(report, raw, data, proof, digest(proof), True)
            except ValueError:
                if not blocked:
                    raise
                checks[name] = "rejected"
                continue
        check(not blocked, "invalid evidence accepted")
        grounding.prepare(report, data, raw, None)
        eligible = [c for c in data["candidates"] if c["allow_title"]]
        check(len(eligible) == int(bool(proof)), "unexpected title coverage")
        checks[name] = [c["synthetic_positions"]["term"] for c in eligible]
    out.mkdir(parents=True, mode=0o700)
    (out / "scan.json").write_bytes((folder / "states.json").read_bytes())
    for key, value in dict(report=report, catalog=raw, **cases).items():
        (out / (key + ".json")).write_bytes(encode(value))
    print("report", digest(report), "scan", report["package_sha256"])
    for key, proof in cases.items():
        print(key, "POSITION_SHA", digest(proof))
    print("eligible before inference", checks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    out = args.out.resolve()
    if out.is_relative_to(ROOT.parents[1]) or args.out.is_symlink() or out.exists():
        parser.error("use a new private directory outside the repository")
    with TemporaryDirectory() as tmp:
        prepare(Path(tmp), out)


if __name__ == "__main__":
    main()
