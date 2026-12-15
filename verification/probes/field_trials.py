"""Anonymous Java reader trial with a separately specified synthetic catalog and reference."""

from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer.field_alignment import Reference, Window, align
from analyzer.reader_usage import usage
from .fixture import JAVA, compile_java, compile_target, target_sources, sets, tool
from .guard import check
from .local_fields import selector

# Reference projection order is unrelated to the reader order. Columns 0 and 3
# have the same distribution in the fit sample but disagree for two identifiers.
REFERENCES = (
    (
        ("110", "Q1", "33", "220"),
        ("220", "Q2", "44", "110"),
        ("110", "Q3", "55", "110"),
        ("220", "Q4", "66", "220"),
        ("110", "Q3", "55", "110"),
    ),
    (
        ("220", "Q8", "11", "220"),
        ("110", "Q5", "77", "110"),
        ("500", "Q6", "88", "220"),
        ("220", "Q7", "99", "500"),
        ("110", "Q5", "77", "110"),
    ),
)


def catalog():
    labels = ["校对值", "设备标识", "读数", "电压等级"]
    cols = [
        dict(
            label=name,
            type="text" if i == 1 else "integer",
            ref=digest(["column", i]),
            primary=i == 1,
            reference="none",
        )
        for i, name in enumerate(labels)
    ]
    obj = dict(id="sample", label="合成投影", ref=digest("object"), columns=cols)
    return dict(
        schema="akg.catalog-projection/1",
        provider="fixture",
        origin="synthetic",
        source=digest("fixture"),
        contract=digest("projection"),
        snapshot=digest("two-windows-v1"),
        objects=[obj],
    )


def collect(root):
    plain, paths = compile_target(root, target_sources())
    report, _ = sets.scan(root, paths, allow=(), codes=())
    check(
        not any(
            k == "string_argument"
            for rows in report["facts"].values()
            for _, k, _ in rows
        ),
        "expected a scan with no allowed keys",
    )
    profile = usage(report)
    shape = selector(profile)
    # This is an allowlist for the compiled Java control, never a name matcher in AKG.
    reader = next(r for r in profile["readers"] if r["ref"] == shape["reader"])
    check(
        shape["entry"] == "goas/Analysis.circuits:(I)Ljava/lang/String;"
        and reader["method"] == "goas/Repository.lines:()Ljava/util/List;",
        "wrong synthetic observation target",
    )
    witness = JAVA / "ReadColumns.java"
    compile_java(plain, [witness], 8)
    for owner, item in report["classes"].items():
        check(
            sha256((plain / (owner + ".class")).read_bytes()).hexdigest()
            == item["sha256"],
            "changed synthetic class",
        )
    output = tool(["java", "-Xmx64m", "-cp", plain, "fixture.probe.ReadColumns"])
    batches = output.decode("ascii").split("---\n")
    check(len(batches) == 3 and not batches.pop(), "missing observed batch")
    snapshot = catalog()
    obj = snapshot["objects"][0]
    fields = tuple((c["ref"], "raw") for c in obj["columns"])
    windows, results = [], []
    for raw, rows in zip(batches, REFERENCES, strict=True):
        records = [tuple(s.split("\t")) for s in raw.splitlines()]
        check(len(records) == len(rows) + 4, "missing ordered results")
        ref = Reference(obj["ref"], fields, rows)
        windows.append(
            Window(
                profile["report"],
                reader["ref"],
                digest(snapshot),
                tuple(records[:-4]),
                (ref,),
            )
        )
        results.append(records[-4:])
    return report, profile, snapshot, windows, results


def change(window, transform):
    (ref,) = window.references
    return replace(
        window, references=(replace(ref, rows=tuple(map(transform, ref.rows))),)
    )


def trial(root):
    _, profile, snapshot, windows, outputs = collect(root)
    fit, held = windows
    result = align(profile, snapshot, fit, held)
    check(
        result["status"] == "sample_candidate"
        and result["marginal_matches"] == 2
        and result["joint_matches"] == 1
        and len(result["selectors"]) == 1
        and [b["label"] for b in result["bindings"]]
        == ["设备标识", "电压等级", "读数"],
        "unexpected field association",
    )
    (shape,) = result["selectors"]
    matched = 0
    for window, cases in zip(windows, outputs, strict=True):
        for mark, criterion, returned in cases:
            expected = [
                row[shape["projection"]]
                for row in window.observed
                if int(row[shape["condition"]]) == int(criterion)
            ]
            check(
                mark == "=" and ",".join(expected) == returned,
                "ordered projection differs",
            )
            matched += 1
    mirror = change(fit, lambda r: (r[3], *r[1:]))
    wrong = change(fit, lambda r: (*r[:3], r[0]))
    # A new exact mapping in the second batch cannot replace the proposed one.
    swapped = change(held, lambda r: (r[3], r[1], r[2], r[0]))
    cases = dict(
        duplicate_column=(mirror, held, "ambiguous"),
        wrong_pair=(wrong, held, "no_joint_match"),
        changed_column=(fit, swapped, "holdout_disagrees"),
        lost_duplicate=(
            replace(fit, observed=fit.observed[:-1]),
            held,
            "no_joint_match",
        ),
    )
    controls = {}
    for key, (first, last, expected) in cases.items():
        item = align(profile, snapshot, first, last)
        check(
            item["status"] == expected
            and not item["bindings"]
            and not item["selectors"],
            "field control was accepted",
        )
        controls[key] = item["status"]
    return dict(
        schema="akg.position-trial/1",
        synthetic=True,
        package=profile["package"],
        profile=digest(profile),
        witness=sha256((JAVA / "ReadColumns.java").read_bytes()).hexdigest(),
        reader_count=len(profile["readers"]),
        columns=sum(len(r["columns"]) for r in profile["readers"]),
        controls=controls,
        sample=result,
        ordered_cases=matched,
        published=False,
        executable=False,
    )


def main():
    with TemporaryDirectory() as folder:
        print(
            json.dumps(
                trial(Path(folder)), sort_keys=True, ensure_ascii=False, indent=2
            )
        )


if __name__ == "__main__":
    main()
