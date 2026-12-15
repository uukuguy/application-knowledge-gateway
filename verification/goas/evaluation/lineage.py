"""Synthetic controls for row/Map data flow. Never run a supplied application."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from analyzer import contextual as ctx
from analyzer.discover import identify
from analyzer.receive import unpack
from analyzer.semantic import contextual_data
from workbench.expressions import unit_view
from .verify import BUILD, ROOT, TARGET, check, compile_to


def scan(folder, service):
    output = folder / "field.json"
    args = [
        sys.executable,
        "-I",
        ROOT.parents[1] / "dist/akg-scan.pyz",
        TARGET / "goas-web.jar",
    ]
    for jar in (
        service,
        TARGET / "goas-common.jar",
        TARGET / "goas-domain.jar",
        TARGET / "goas-repository.jar",
    ):
        args.extend(["--dep", jar])
    keys = folder / "keys"
    keys.write_text("lines\nratings\n")
    subprocess.run([*args, "--facts", "--allow-keys", keys, "-o", output], check=True)
    return identify(
        unpack(output.read_bytes()),
        (ROOT / "anchors.txt").read_text().splitlines(),
        ["dcloud/", "com/alibaba/"],
    )


def run_fixture(service, *files):
    cp = os.pathsep.join(
        map(
            str,
            [
                service,
                BUILD / "offline.jar",
                *(
                    j
                    for j in sorted(TARGET.glob("*.jar"))
                    if j.name != "goas-service.jar"
                ),
            ],
        )
    )
    return subprocess.run(
        [
            "java",
            "-cp",
            cp,
            "fixture.Runner",
            "500",
            "5",
            "A",
            "B",
            ROOT / "fixtures/base.properties",
            *files,
        ],
        capture_output=True,
        text=True,
    )


def variant(folder, before, after):
    src = folder / "Analysis.java"
    code = (ROOT / "source/Analysis.java").read_text()
    check(code.count(before), 1, "unique variant")
    src.write_text(code.replace(before, after))
    compile_to(folder, [src], sorted(TARGET.glob("*.jar")))
    service = folder / "variant.jar"
    with ZipFile(service, "w") as jar:
        jar.write(folder / "goas/Analysis.class", "goas/Analysis.class")
    return service


def verify_sources(report, column, mapped=1):
    (binding,) = report["operand_sources"]
    x, y = binding["x"], binding["y"]
    check(
        (x["column"], y["column"], x["key"], y["key"]),
        (column, mapped, 0, 0),
        "value and key columns",
    )
    for source, anchor in [(x, "AclineDevMeasure"), (y, "PwrgridMeasure")]:
        path = [report["calls"][i] for i in source["path"]]
        check(path[0]["offset"], source["source"], "first call")
        check(path[-1]["callee"].split(".")[1].split(":")[0], anchor, "bus endpoint")
    data = contextual_data(report, "", True)
    catalog = ctx.project_catalog(json.loads((ROOT / "catalog.json").read_text()))
    graph = ctx.paths(report)
    seen = []
    for i, unit in enumerate(report["units"]):
        request = ctx.context_for(data, graph, [i], catalog, {}, {})
        view = unit_view(report, unit, "synthetic")
        if "goas/" in json.dumps(request):
            raise ValueError("unmasked signature")
        roots = [
            t
            for group in request.get("expressions", {}).values()
            for t in group
            if "sources" in t
        ]
        if not roots:
            check(any("sources" in t for t in view["trees"]), False, "isolated scopes")
            continue
        (tree,) = roots
        (visible,) = [t for t in view["trees"] if "sources" in t]
        seen.append(visible["role"])
        for key, term in [("x", "line"), ("y", "rating")]:
            source = tree["sources"][key]
            check(source["path"], visible["sources"][key]["path"], "shared path")
            hits = request["candidates"][0]["catalog_hits"][term]
            check(bool(set(hits).intersection(source["path"])), True, "catalog object")
    check(sorted(seen), ["downstream", "entry"], "role isolation")


def abstain(request):
    return dict(
        items=[
            dict(
                id=c["id"],
                decision="abstain",
                title="",
                question="列定义？",
                basis="合成回放",
                unknowns=["未确认"],
                site_ids=c["entry_sites"],
                unit_refs=[],
                catalog_refs=[],
            )
            for c in request["candidates"]
        ]
    )


def offline_audit(
    report, raw, inputs=None, *, grounded=False, bind_arguments=False, position_trial=None
):
    """Deterministic abstentions for offline replay and read-only review tests."""
    from hashlib import sha256
    from analyzer import metrics, grounding
    from analyzer.semantic import SYSTEM, validate
    from workbench.expressions import SCHEMA

    data = contextual_data(report, "", True)
    metrics.attach(report, raw, inputs, data)
    if position_trial is not None:
        from analyzer import position_evidence

        position_evidence.attach(report, raw, data, position_trial, ctx.digest(position_trial), True)
    if grounded:
        grounding.prepare(report, data, raw, inputs)
        if data.get("scope_policy"):
            data["scope_review"] = True

    if bind_arguments:
        from analyzer import argument_flow

        argument_flow.attach(report, data, ctx.project_catalog(raw))

    def respond(request):
        stub = abstain(request)
        if not grounded:
            return stub
        for item in stub["items"]:
            for k in ("site_ids", "unit_refs", "basis"):
                del item[k]
        return grounding.bind(request, stub)

    items, stages = ctx.run(
        report,
        data,
        ctx.project_catalog(raw),
        {},
        respond,
        validate,
    )
    audit = dict(
        report=ctx.digest(report),
        model="offline",
        profile="0" * 64,
        prompt_sha256=sha256(
            (grounding.SYSTEM if grounded else SYSTEM + ctx.INSTRUCTIONS).encode()
        ).hexdigest(),
        masked=True,
        context_chars=0,
        context_digest=ctx.digest(""),
        request_sha256=ctx.digest(stages),
        stages=stages,
        expression_schema=SCHEMA,
        catalog=ctx.digest(raw),
        prior=None,
        items=items,
    )
    if position_trial is not None:
        audit.update(position_trial=position_trial,position_sha256=ctx.digest(position_trial))
    if inputs:
        audit["metric_inputs"] = inputs
    if grounded:
        audit["grounding"] = grounding.SCHEMA
    if "argument_policy" in data:
        audit["argument_policy"] = data["argument_policy"]
    if "scope_policy" in data:
        audit["scope_policy"] = data["scope_policy"]
        audit["scope_review"] = True
    return audit


def verify_import(report, directory):
    """Offline abstentions test replay without supplying a business answer."""
    from analyzer.semantic import validate, annotations
    from analyzer.known import export
    from analyzer.store import save
    from workbench.drafts import Drafts

    raw = json.loads((ROOT / "catalog.json").read_text())
    audit = offline_audit(report, raw)
    save(report, directory, "lab", audit=audit, catalog=raw)
    db = Drafts(directory)
    for row in db.list():
        draft = db.get(row["id"])
        view = db.expressions(draft)
        for tree in view["trees"]:
            if "sources" not in tree:
                continue
            for key, label in [("x", "线路"), ("y", "设备额定值")]:
                source = tree["sources"][key]
                check(
                    [h["label"] for h in source["catalog"]], [label], "scoped catalog"
                )
            check(draft["document"]["logic_ir"]["rules"], [], "no execution")
            if tree["role"] == "entry":
                x = tree["sources"]["x"]
                draft["document"]["knowledge"]["evidence"].append(
                    dict(
                        project="AKG-Operand",
                        ref=ctx.digest(raw),
                        item=x["review_id"],
                        scope="line · 有功潮流",
                    )
                )
                db.save(draft)
    prior = export(report, directory, "lab", fields=True)
    check(prior["units"], [], "abstention remains unnamed")
    (choice,) = prior["fields"]
    data = contextual_data(report, "", True)
    catalog = ctx.project_catalog(raw)
    ctx.apply_reviews(data, prior, catalog, ctx.digest(raw))
    reviewed = [c for c in data["candidates"] if "reviewed_fields" in c]
    check([c["id"] for c in reviewed], [choice["id"]], "only reviewed unit")
    check("goas/" in json.dumps(reviewed), False, "masked review")
    items, stages = ctx.run(report, data, catalog, {}, abstain, validate)
    annotations(
        report,
        dict(
            audit,
            prior=prior,
            items=items,
            stages=stages,
            request_sha256=ctx.digest(stages),
        ),
        raw,
    )
    for change in (dict(catalog="0" * 64), dict(field="unknown"), dict(operand="y")):
        try:
            ctx.apply_reviews(
                contextual_data(report, "", True),
                dict(prior, fields=[dict(choice, **change)]),
                catalog,
                ctx.digest(raw),
            )
        except ValueError:
            continue
        raise ValueError("stale or unrelated choice accepted")


def main():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        base = TARGET / "goas-service.jar"
        report = scan(root, base)
        verify_sources(report, 2)
        verify_import(report, root / "drafts")
        check(run_fixture(base).stdout.splitlines()[4], "[L1]", "baseline")
        swapped = root / "swap"
        swapped.mkdir()
        changed = variant(swapped, "Long.parseLong(line[2])", "Long.parseLong(line[1])")
        other = scan(swapped, changed)
        check(other["calls"], report["calls"], "unchanged bus calls")
        verify_sources(other, 1)
        check(
            run_fixture(changed).stdout.splitlines()[4],
            "[L1, L2, L3]",
            "changed column",
        )
        rhs = root / "argument"
        rhs.mkdir()
        remapped = variant(rhs, "repo.ratings(), 1", "repo.ratings(), 2")
        other = scan(rhs, remapped)
        check(other["calls"], report["calls"], "same calls for changed map argument")
        verify_sources(other, 2, 2)
        extended = root / "extended.properties"
        extended.write_text("ratings=L1,100,200;L2,100,20;L3,80,80\n")
        check(
            run_fixture(base, extended).stdout.splitlines()[4],
            "[L1]",
            "original map argument",
        )
        check(
            run_fixture(remapped, extended).stdout.splitlines()[4],
            "[L2]",
            "changed map argument",
        )
        missing = root / "missing.properties"
        missing.write_text("ratings=L2,100;L3,80\n")
        failed = run_fixture(base, missing)
        check(
            (
                failed.returncode != 0,
                "IllegalStateException: missing rating" in failed.stderr,
                len(failed.stdout.splitlines()),
            ),
            (True, True, 4),
            "missing key stops before result",
        )
        check(
            report["operand_sources"][0]["y"]["throw_if_null_or_nonpositive"],
            90,
            "guard",
        )
        broken = root / "changed-guard"
        broken.mkdir()
        altered = variant(broken, "rating <= 0", "rating < 0")
        check(scan(broken, altered).get("operand_sources"), None, "unsupported guard")
        print(
            "GOAS B05: x[2] -> x[1], 1 -> 3 selected; y[1] -> y[2], L1 -> L2; missing key throws; altered guard unresolved"
        )


if __name__ == "__main__":
    main()
