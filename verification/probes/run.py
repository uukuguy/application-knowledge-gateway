"""One automated experiment. Run all fixture cases but build just the selected operator."""

import argparse
import asyncio
import json
import logging
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer.metrics import verify as metric_check
from workbench.observations import backend_checked
from . import client, operator_build, reuse, variants
from .backend import direct, profile_path
from .embedded import verify as verify_direct
from .fixture import ENTRIES, Fixture, functions, state_eval, sets
from .guard import check, Stopped
from .local import sample, pair
from .observe import run
from .selection import select


VERSIONS = {5: "goas-llm-sets", 6: "goas-llm-functions", 7: "goas-llm-states"}


def controls(name):
    """Source perturbations are sealed test data, never tool arguments."""
    if name == "circuits":
        yield "hit", (500,), {}
        yield "miss", (330,), {}
        yield "duplicates", (110,), dict(lines="X,110;X,220;X,110")
        yield "empty", (110,), dict(lines="")
    elif name == "channels":
        for code, params in [
            ("forward", (5, "A", "B")),
            ("endpoint", (6, "A", "B")),
            ("reverse", (6, "B", "A")),
        ]:
            yield code, params, {}
    else:
        yield "baseline", (), {}
        for label, changes in {
            "stations": [("duplicate_id", dict(stations="A,One;A,Two"))],
            "demand": [("zero", dict(loads="A,1000;A,-1000"))],
            "status": [
                ("quality_skip", dict(units="G,?,bad")),
                ("invalid_value", dict(units="G,?,ok")),
                ("replace", dict(units="G,1,ok;G,0,ok")),
                ("zero", dict(units="G,0,ok")),
            ],
            "heavy": [
                ("equal_negative", dict(lines="A,110,-90", ratings="A,100")),
                ("below", dict(lines="A,110,89", ratings="A,100")),
                ("guard", dict(ratings="")),
            ],
            "flow": [("reverse", dict(members="L1,-1;L2,1"))],
            "margin": [("fallback", dict(limit=",60"))],
            "balance": [
                ("primary", dict(energy="90,12,100")),
                ("invalid_primary", dict(energy="90,x,100")),
            ],
            "risk": [
                ("negative", dict(limit="0,30")),
                ("no_heavy", dict(ratings="L1,200;L2,200;L3,200")),
                (
                    "imbalance",
                    dict(ratings="L1,200;L2,200;L3,200", energy="101,10,100"),
                ),
                ("no_backup", dict(energy="90,12,100")),
            ],
        }.get(name, []):
            yield label, (), changes


def task(fixture, name):
    """The replayed scan, columns and target bytecode must be from the same revision."""
    entry = ENTRIES[name]
    logic = next(
        u["logic"] for u in fixture.program["units"] if u["logic"]["entry"] == entry
    )
    revision = fixture.revision
    ns = VERSIONS[fixture.version]
    metrics = metric_check(fixture.report, fixture.catalog, fixture.inputs)
    return dict(
        schema="akg.runtime-observation/1",
        report=revision,
        entry=entry,
        draft=digest([ns, entry, revision])[:32],
        observed=logic["observed"],
        package=fixture.report["package_sha256"],
        observer=fixture.instrumentation,
        check=digest(metrics),
        namespace=ns,
        executable=False,
        application="synthetic_goas",
        production_verified=False,
    )


def synthetic(layers, *, group_arguments=False):
    for name, entry in ENTRIES.items():
        version = 6 if entry in functions.ENTRIES else 5 if entry == sets.ENTRY else 7
        env = layers[version]
        cases = []
        groups = {} if group_arguments else None
        for label, args, edits in controls(name):
            result = run(
                env,
                name,
                dict(state_eval.FIXTURE, **edits),
                args,
                synthetic=True,
                argument_groups=groups,
            )
            cases.append(dict(case=label, params=list(args), **result))
        yield dict(task(env, name), source={"kind": "synthetic"}, cases=cases)


def masked_operator_cases(source, args):
    # Retain duplicate identity within this batch, never pass a provider identifier to a separate process.
    names, lines = {}, []
    for row in source:
        token = names.setdefault(row["line_id"], f"R{len(names)}")
        lines.append(dict(row, line_id=token))
    protocol = []
    for k in args:
        expected = [names[uid] for uid in select(source, k)]
        check(expected == select(lines, k), "masked row order changed")
        protocol.append((dict(lines=lines, voltage_kv=k), expected))
    return protocol


async def historical(env, profile, limit, contrast):
    results = []
    protocol = []
    backend_check = None
    for name in ("stations", "circuits"):
        batch = await direct(name, limit, profile)
        if contrast:
            pair(batch, await sample(name, limit))
        cases = []
        choices = list(batch.voltages[:4])
        if name == "circuits":
            check(choices, "unresolved voltage")
            backend_check = verify_direct(batch)
            # Compare the same batch using values present and absent from the sample.
            choices.append(next(k for k in range(1, 34) if k not in batch.voltages))
            protocol = masked_operator_cases(batch.lines, choices)
        for i, kv in enumerate(choices or [None]):
            ids = None if kv is None else select(batch.lines, kv)
            result = run(
                env,
                name,
                batch.inputs,
                () if kv is None else (kv,),
                synthetic=False,
                projection=ids,
            )
            if kv is not None:
                check(
                    len(ids) == len(protocol[i][1]),
                    "anonymization changed the projection",
                )
                result["operator_matches"] = (
                    result["status"] == "match"
                    and result["projection_matches"]
                    and result["result_rows"] == len(ids)
                )
                if result["operator_matches"] is not True:
                    result["status"] = "different"
            label = (
                "sample"
                if kv is None
                else "hit_" + str(i + 1)
                if kv in batch.voltages
                else "absent"
            )
            cases.append(dict(case=label, **result))
        results.append(dict(task(env, name), source=batch.evidence, cases=cases))
    return results, protocol, backend_check


def sample_receipt(row, matched):
    """Proof contains references and counts only, never the transient identifiers."""
    op = row["operator"]
    challenge = op["reuse"]
    check(
        [t["result_rows"] for t in row["cases"]] == matched
        and all(t["operator_matches"] for t in row["cases"]),
        "operator and original JVM disagree",
    )
    return dict(
        schema="akg.masked-reuse/1",
        source=digest(row["source"]),
        cases=digest(row["cases"]),
        reports=[row["report"], challenge["second"], challenge["loops"]["report"]],
        candidate=op["candidate"],
        operator=op["operator"],
        revision=op["revision"],
        entries=[1, challenge["selected"], len(challenge["loops"]["candidates"])],
        counts=matched,
        ordered=True,
        production_verified=False,
        executable=False,
    )


async def experiment(folder, output, mode, profile=None, limit=12, directory=None):
    base = Fixture(folder)
    current = base.for_version(6)
    records = []
    protocol = []
    backend_check = None
    layers = {7: base, 6: current}
    if mode == "fixture":
        layers[5] = base.for_version(5)
        records.extend(synthetic(layers, group_arguments=True))
        from .thresholds import experiment as verify_boundary
        from .predicates import experiment as verify_predicate
        from .predicate_use import experiment as verify_use
        from .decisions import experiment as verify_decision

        boundary = verify_boundary(base)
        (target,) = [r for r in records if r["entry"] == boundary["entry"]]
        target["threshold_experiment"] = boundary
        predicate, proof = verify_predicate(base)
        check(predicate["evidence"]["entry"] == target["entry"], "different comparison")
        target["predicate_experiment"] = proof
        usage = verify_use(base, predicate, proof)
        target["predicate_use_experiment"] = usage
        print("Predicate consumption", len(usage["trials"]), "checked", digest(usage))
        print(
            "Scalar calculation controls",
            len(proof["trials"]),
            "checked",
            digest(proof),
        )
        print(
            "Generated threshold controls",
            len(boundary["trials"]),
            "matched",
            digest(boundary),
        )
        decision = verify_decision(base)
        (target,) = [r for r in records if r["entry"] == decision["entry"]]
        target["decision_experiment"] = decision
        print(
            "Generated short-circuit controls",
            len(decision["trials"]),
            "matched",
            digest(decision),
        )
    if mode in ("sqlite", "contrast"):
        records, protocol, backend_check = await historical(
            current, profile, limit, mode == "contrast"
        )
    bundle = folder / "line-selector.pyz"
    proof = operator_build.package(current, bundle)
    invocation = await client.verify(bundle, proof, protocol)
    with TemporaryDirectory() as tmp:
        caller = Path(tmp) / "caller"
        challenge = await reuse.experiment(caller, current, bundle, proof)
        matched = variants.verify_masked(caller, protocol) if protocol else None
    candidate = operator_build.check_candidate(current)
    check(proof["proof"]["candidate"] == candidate["revision"], "changed candidate")
    for row in records:
        if row["entry"] == candidate["evidence"]["entry"]:
            row["operator"] = dict(
                invocation,
                candidate=candidate["revision"],
                operator=candidate["operator"],
                validation=proof["proof"]["validation"],
                code=proof["proof"]["code"],
                reuse=challenge,
            )
            if mode == "fixture":
                from .consumers import experiment as verify_renderers

                boundary = await verify_renderers(current, bundle, proof)
                row["operator"]["boundary"] = boundary
                print("Selector rendering controls", digest(boundary))
            if matched is not None:
                row["operator"]["sample_reuse"] = sample_receipt(row, matched)
                row["operator"]["backend_check"] = backend_check
                check(
                    backend_checked(row["source"], row["operator"]),
                    "direct selector and cross-caller trials differ",
                )
                print(
                    "Masked backend comparison, 5 entries and one operator, counts",
                    matched,
                )
    report = dict(
        schema="akg.probe-run/1",
        mode=mode,
        records=records,
        preview=proof,
        reuse=challenge,
        mcp=invocation,
        executable=False,
    )
    if mode == "operator":
        from .delivery import build

        report["delivery"] = await build(bundle, proof, output / "operator-preview.zip")
        print("Importable selector SHA-256", report["delivery"]["module"])
        print("Operator delivery SHA-256", report["delivery"]["sha256"])
    with (output / "observations.json").open("x", encoding="utf-8") as dest:
        json.dump(report, dest, ensure_ascii=False, sort_keys=True)
    for row in records:
        print(
            row["entry"],
            row["source"]["kind"],
            "cases",
            len(row["cases"]),
            "differences",
            sum(c["status"] != "match" for c in row["cases"]),
            "returns",
            [c.get("result_rows", c["outcome"]) for c in row["cases"]],
        )
    print(
        "MCP",
        invocation["name"],
        "revision",
        invocation["revision"],
        "accepted",
        invocation["confirmed"],
        "rejected",
        invocation["rejected"],
    )
    print(
        "Reused by",
        challenge["selected"],
        "other synthetic entries, cases",
        challenge["cases"],
        "control differences",
        challenge["differences"],
    )
    if not any(c["status"] != "match" for r in records for c in r["cases"]):
        with (output / bundle.name).open("xb") as destination:
            destination.write(bundle.read_bytes())
        print("Preview SHA-256", invocation["archive"])
    loops = challenge["loops"]
    print(
        "Ordered loop callers",
        len(loops["candidates"]),
        "cases",
        loops["cases"],
        "control differences",
        loops["differences"],
    )
    if directory:
        from .install import install

        print("Observations added", install(directory, layers, records))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("fixture", "sqlite", "contrast", "operator"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--draft-dir", type=Path)
    parser.add_argument("--limit", type=int, choices=range(1, 33), default=12)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    os.umask(0o077)
    try:
        if args.mode == "operator":
            check(not args.draft_dir, "operator-only experiment has no draft writes")
        path = args.out.resolve()
        check(
            not path.is_relative_to(Path(__file__).resolve().parents[2]),
            "choose a new private output directory outside the repository",
        )
        check(not args.out.is_symlink(), "use a new output directory")
        args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
        profile = profile_path()
        with TemporaryDirectory() as tmp:
            report = asyncio.run(
                experiment(
                    Path(tmp), args.out, args.mode, profile, args.limit, args.draft_dir
                )
            )
        return int(
            any(
                c["status"] != "match"
                for row in report["records"]
                for c in row["cases"]
            )
        )
    except Exception as error:
        # Upstream exceptions can contain source values. Do not print provider diagnostics.
        while isinstance(error, ExceptionGroup) and len(error.exceptions) == 1:
            error = error.exceptions[0]
        print(
            "Probe stopped",
            str(error) if isinstance(error, Stopped) else type(error).__name__,
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
