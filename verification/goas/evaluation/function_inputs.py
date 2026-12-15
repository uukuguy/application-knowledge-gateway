"""Assemble versioned synthetic contracts without reading code or the answer key."""

import json
from .sets import contracts as base_contracts
from .verify import ROOT, BUILD


def contracts():
    catalog, inputs = base_contracts()
    rows, dictionary = inputs["rows"], inputs["dictionary"]
    rows["schema"] = "akg.synthetic-rows/4"
    dictionary["schema"] = "akg.synthetic-metrics/4"

    def extra(name):
        value = json.loads((ROOT / "functions" / name).read_text())
        if value["scope"] != rows["scope"] or value["synthetic"] is not True:
            raise ValueError("expected a synthetic supplement")
        return value

    # These sources share the same synthetic list encoding, adapter and grid API.
    template = next(s for s in rows["sources"] if s["key"] == "history")
    rows["sources"].extend(
        dict(template, **s) for s in extra("extra-rows.json")["sources"]
    )
    fields = extra("extra-fields.json")
    for group in ("metrics", "attributes"):
        dictionary[group].extend(fields[group])
    return catalog, inputs


def write(folder, catalog, inputs):
    folder.mkdir(exist_ok=True, parents=True)
    for name, item in [
        ("catalog", catalog),
        ("row-contract", inputs["rows"]),
        ("metric-dictionary", inputs["dictionary"]),
    ]:
        (folder / (name + ".json")).write_text(
            json.dumps(item, ensure_ascii=False, indent=2) + "\n"
        )
    print("Synthetic contracts only", folder)


def main():
    write(BUILD / "functions", *contracts())


if __name__ == "__main__":
    main()
