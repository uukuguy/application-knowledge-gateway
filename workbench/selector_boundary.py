"""Public synthetic controls for the ordered selector and the application's text renderer."""

import re

from akg.knowledge import digest

SCHEMA = "akg.selector-boundary/1"
SEPARATORS = {"comma": ",", "colon": ":", "semicolon": ";"}
# Only these public synthetic lists may be shown as examples. None are historical rows.
OUTPUTS = [["X:Y", "Z"], ["X", "Y:Z"], ["X:Y:Z"], ["Z", "X", "Z"], [], ["中", "北"]]
COLLISIONS = (0, 1, 2)
HEX = re.compile("[a-f0-9]{64}")


def public_cases():
    """The identical fixed inputs are used for the MCP trial and read-only display."""
    cases = []
    for ids in OUTPUTS:
        rows = [dict(line_id=key, voltage_kv=110) for key in ids]
        rows.insert(len(rows) // 2, dict(line_id="skip", voltage_kv=220))
        cases.append((dict(lines=rows, voltage_kv=110), list(ids)))
    return cases


def example(name, revision):
    arguments, ids = public_cases()[3]
    return dict(
        params=dict(name=name, arguments=dict(arguments, expected_revision=revision)),
        structuredContent=dict(
            line_ids=ids,
            count=len(ids),
            revision=revision,
            production_authorized=False,
        ),
    )


def python_example():
    """Read-only sample. All literals come from fixed public cases, never drafts."""
    args, ids = public_cases()[3]
    rows = "".join(f"    {row!r},\n" for row in args["lines"])
    return (
        "from akg_line_selector import select_line_ids_by_voltage\n\n"
        f"lines = [\n{rows}]\n"
        f"ids = select_line_ids_by_voltage(lines, {args['voltage_kv']})\n"
        f"assert ids == {ids!r}"
    )


def backend_summary(source, module, counts):
    """A bounded direct comparison carries no business IDs, codes or query arguments."""
    return dict(
        schema="akg.local-selector-check/1",
        source=digest(source),
        module_sha256=module,
        access=source["access"],
        environment=source["environment"],
        snapshot=source["snapshot"],
        wheels=source.get("wheels", {}),
        accepted=source["accepted"],
        skipped=source["skipped"],
        all_sample_rows_checked=not any(source["skipped"].values()),
        source_truncated=source["receipts"][0]["truncated"],
        matched_rows=counts,
        ordered_match=True,
        application_verified=False,
        production_authorized=False,
    )


def accepted(item, op):
    """Validate the recorded comparison, including the unrecognized fourth renderer."""
    proof = op["boundary"]
    if not (
        set(proof)
        == {
            "schema",
            "observer",
            "operator",
            "variants",
            "unsupported",
            "mcp",
            "production_verified",
            "executable",
        }
        and item["source"] == {"kind": "synthetic"}
        and proof["schema"] == SCHEMA
        and proof["observer"] == item["observer"]
        and proof["operator"] == op["operator"]
        and proof["executable"] is proof["production_verified"] is False
        and set(proof["mcp"])
        == {"name", "revision", "archive", "confirmed", "rejected", "authorized"}
        and proof["mcp"]["authorized"] is False
        and all(proof["mcp"][k] == op[k] for k in ("revision", "archive", "name"))
        and proof["mcp"]["confirmed"] == len(OUTPUTS) + 2
        and proof["mcp"]["rejected"] == 7
        and set(proof["unsupported"]) == {"report", "reason"}
        and proof["unsupported"]["reason"] == "unresolved_return"
        and set(proof["variants"]) == set(SEPARATORS)
    ):
        return False
    refs = [proof["unsupported"]["report"]]
    for name, symbol in SEPARATORS.items():
        variant = proof["variants"][name]
        outputs = [symbol.join(ids) for ids in OUTPUTS]
        if not (
            set(variant)
            == {
                "report",
                "candidate",
                "rows",
                "rendered",
                "projected",
                "witness",
                "detected",
            }
            and type(variant["detected"]) is int
            and variant["rows"] == [len(ids) for ids in OUTPUTS]
            and all(type(n) is int for n in variant["rows"])
            and variant["rendered"] == digest(outputs)
            and variant["projected"] == digest(OUTPUTS)
            and variant["detected"] == (len(COLLISIONS) if name == "colon" else 0)
        ):
            return False
        refs.extend([variant["report"], variant["candidate"], variant["witness"]])
    base = proof["variants"]["comma"]
    return (
        all(HEX.fullmatch(ref) for ref in refs)
        and len(refs) == len(set(refs))
        and base["report"] == item["report"]
        and base["candidate"] == op["candidate"]
    )


def examples():
    return [
        dict(ids=OUTPUTS[i], rendered=SEPARATORS["colon"].join(OUTPUTS[i]))
        for i in COLLISIONS
    ]
