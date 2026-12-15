"""Second synthetic application sharing only the existing reader contracts."""

from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from analyzer.discover import identify
from analyzer.receive import unpack
from .fixture import JAVA, ROOT, STUBS, check, compile_java, tool, function_inputs, sets


def single_reader(package, report):
    # Keep the four-anchor report too. The second pass is explicitly a single-reader study.
    anchors = {a for unit in report["units"] for a in unit["anchors"]}
    if len(anchors) != 1:
        raise ValueError("unexpected fixture scope")
    raw = package.read_bytes()
    snapshot = unpack(raw, report["package_sha256"])
    result = identify(snapshot, anchors, report["external"])
    result["package_sha256"] = report["package_sha256"]
    return result


def scan(folder, shared, *, loops=False, legacy=False, focused=False):
    folder.mkdir()
    classes = folder / "variant"
    sources = [ROOT / "offline" / (n + ".java") for n in STUBS]
    sources += [ROOT / "source" / (n + ".java") for n in ("BusReader", "Repository")]
    compile_java(
        classes,
        sources
        + [
            JAVA / "VariantFilters.java",
            JAVA / "LoopFilters.java",
            JAVA / "VariantOracle.java",
        ],
        8,
    )
    application = folder / "filters.jar"
    with ZipFile(application, "x") as out:
        member = (
            "variation/LoopFilters.class" if loops else "variation/VariantFilters.class"
        )
        out.writestr(ZipInfo(member), (classes / member).read_bytes())
    # Verify that both caller applications use bit-identical reader and adapter classes.
    for owner in ("BusReader", "Repository"):
        name = "goas/" + owner + ".class"
        check(
            (classes / name).read_bytes() == (shared.plain / name).read_bytes(),
            "changed readers",
        )
    report, _ = sets.scan(
        folder,
        dict(shared.paths, web=application),
        functions=True,
        loops=loops and not legacy,
    )
    for name in (member, "goas/Repository.class", "goas/BusReader.class"):
        check(
            sha256((classes / name).read_bytes()).hexdigest()
            == report["classes"][name.removesuffix(".class")]["sha256"],
            "variant class differs from the field scan",
        )
    if focused:
        report = single_reader(
            folder / ("ordered.json" if loops and not legacy else "functions.json"),
            report,
        )
    return report, *contracts()


def contracts():
    catalog, inputs = function_inputs.contracts()
    item = next(o for o in catalog["object_types"] if o["object_type"] == "line")
    item["field_labels"].append("备用标识")
    source = next(s for s in inputs["rows"]["sources"] if s["key"] == "lines")
    source["columns"].append(dict(name="alternative", kind="text", domain="equipment"))
    inputs["dictionary"]["attributes"].append(
        dict(
            code="TEST.ALT",
            name="alternative",
            object="line",
            field="备用标识",
            key="lines",
            column=3,
            kind="text",
            domain="equipment",
        )
    )
    return catalog, inputs


def compare(folder, *, loops=False):
    # Includes a collision across fields, duplicate IDs, a different output column and no matches.
    rows = ["A,110,20,Z;A,110,30,Y;B,220,110,X", "D,220,220,D", "T,0,-1,K;U,-1,0,G", ""]
    if loops:
        rows.extend(
            ["Z,110,110,X;B,110,10,Y;Z,110,0,A", "K,-2147483648,-1,Y;A,2147483647,1,X"]
        )
    keys = (-1, 0, 20, 110, 220, 999)
    if loops:
        keys += (-(2**31), 2**31 - 1)
    cases = [(k, r) for k in keys for r in rows]
    data = "".join(f"{k}\t{r}\n" for k, r in cases).encode("ascii")
    results = tool(
        [
            "java",
            "-Xmx64m",
            "-cp",
            Path(folder) / "variant",
            "variation.VariantOracle",
            *(["loop"] if loops else []),
        ],
        data,
    )
    for (k, items), line in zip(
        cases, results.decode("ascii").splitlines(), strict=True
    ):
        yield (
            k,
            [s.split(",") for s in items.split(";")] if items else [],
            line.split("\t"),
        )


def masked_payload(protocol):
    """Only the two authorized columns, with a batch-local row identity."""
    check(2 <= len(protocol) <= 5, "missing sample criteria")
    lines = protocol[0][0]["lines"]
    check(1 <= len(lines) <= 32, "invalid sample count")
    seen, cells = {}, []
    for row in lines:
        uid = row["line_id"]
        kv = row["voltage_kv"]
        check(
            set(row) == {"line_id", "voltage_kv"}
            and type(uid) is str
            and uid == seen.setdefault(uid, f"R{len(seen)}")
            and type(kv) is int
            and 0 < kv < 2**31,
            "invalid masked row",
        )
        cells.append(f"{uid},{kv}")
    keys = set()
    contents = []
    for args, expected in protocol:
        voltage = args["voltage_kv"]
        check(
            set(args) == {"lines", "voltage_kv"}
            and args["lines"] == lines
            and type(voltage) is int
            and 0 < voltage < 2**31
            and voltage not in keys
            and expected == [r["line_id"] for r in lines if r["voltage_kv"] == voltage],
            "masked selection mismatch",
        )
        keys.add(voltage)
        contents.append(f"{voltage}\t" + ";".join(cells) + "\n")
    check(
        all(ids for _, ids in protocol[:-1]) and not protocol[-1][1],
        "expected matched and absent criteria",
    )
    return "".join(contents).encode("ascii")


def verify_masked(folder, protocol):
    """No sorting or set conversion. Only the two verified entries per caller are run."""
    payload = masked_payload(protocol)
    for subdir, flag in [
        (folder, "selected-stream"),
        (folder / "ordered", "selected-loop"),
    ]:
        output = tool(
            [
                "java",
                "-Xmx64m",
                "-cp",
                subdir / "variant",
                "variation.VariantOracle",
                flag,
            ],
            payload,
        )
        for (_, ids), line in zip(
            protocol, output.decode("ascii").splitlines(), strict=True
        ):
            expected = ",".join(ids)
            check(line.split("\t") == [expected, expected], "masked caller differs")
    return [len(ids) for _, ids in protocol]
