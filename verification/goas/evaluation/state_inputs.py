"""Only synthetic row layouts and approved test codes. No business unit labels."""

from .function_inputs import contracts as base_contracts, write
from .verify import ROOT, BUILD


def codes():
    return (ROOT / "states/approved-codes.txt").read_text().splitlines()


def contracts():
    catalog, inputs = base_contracts()
    generator = next(
        x for x in catalog["object_types"] if x["object_type"] == "generator"
    )
    generator["field_labels"].insert(0, "标识")
    rows, dictionary = inputs["rows"], inputs["dictionary"]
    rows["schema"] = "akg.synthetic-rows/5"
    dictionary.update(schema="akg.synthetic-metrics/5", state_codes=codes())
    source = next(s for s in rows["sources"] if s["key"] == "lines")
    anchor = next(
        a
        for a in (ROOT / "anchors.txt").read_text().splitlines()
        if ".GeneratorDevMeasure:" in a
    )
    row = dict(
        source,
        key="units",
        reader="goas/Repository.generators:()Ljava/util/List;",
        object="generator",
        anchor=anchor,
        columns=[
            dict(name="generator_id", kind="text", domain="generator"),
            dict(name="active", unit="MW"),
            dict(name="quality", kind="text", domain="quality"),
        ],
    )
    rows["sources"].append(row)
    for n, code, field in [
        (0, "GENERATOR_ID", "标识"),
        (2, "GENERATOR_QUALITY", "质量标志"),
    ]:
        dictionary["attributes"].append(
            dict(
                row["columns"][n],
                key="units",
                column=n,
                object="generator",
                code="GOAS." + code,
                field=field,
            )
        )
    dictionary["metrics"].append(
        dict(
            row["columns"][1],
            key="units",
            column=1,
            object="generator",
            field="有功出力",
            code="GOAS.GENERATOR_MW",
            quantity="active_power",
        )
    )
    return catalog, inputs


if __name__ == "__main__":
    write(BUILD / "states", *contracts())
