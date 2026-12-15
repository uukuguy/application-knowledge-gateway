"""Bind callback columns to their originating reader, never to adjacent catalog rows."""

from .metrics import require, resolve, resolve_row
from .pipelines import verify_report
from .returns import walk
from .set_fields import attribute
from . import ordered_rows

# The fixture has independent source units. An arbitrary division is not a unit conversion.
SCALES = {
    ("active_power", "kW", 1000.0): "MW",
    ("energy", "kWh", 1000.0): "MWh",
}


def pipeline_reads(report, unit, expr, rows, dictionary, catalog):
    method = unit["entry"]
    current = expr
    stages = []
    if expr["op"] == "join_text":
        current = expr["children"][0]
        while current["op"] in ("map_rows", "filter_rows"):
            stages.append(current)
            current = current["children"][0]
        require(stages and stages[0]["op"] == "map_rows", "missing projection")
    else:
        current = expr["children"][0]
    path = current.get("path")
    require(
        current["op"] == "call"
        and path
        and current["site"] == path[0]
        and set(path) <= set(unit["site_ids"])
        and report["calls"][path[0]]["callee"] == current["callee"],
        "unbound function source",
    )
    origin = dict(source=current["offset"], path=path)
    row = resolve_row(report, method, origin, rows["sources"])
    require(row["encoding"] == "rows", "pipeline needs a row contract")
    reads = []
    result = dict(method=method, offset=expr["offset"], kind=expr["op"], reads=reads)

    def read(leaf, role, callback=None):
        if leaf["op"] == "array_index":
            col = leaf["children"][1]["value"]
        else:
            require(leaf["op"] == "row_column", "missing row column")
            col = leaf["value"]
        require(
            type(col) is int and 0 <= col < len(row["columns"]),
            "invalid function column",
        )
        column = row["columns"][col]
        if "unit" in column:
            scalar = dict(origin, column=col, encoding="rows")
            value = resolve(
                report,
                dict(method=method, scalar=scalar),
                "scalar",
                rows["sources"],
                dictionary["metrics"],
                catalog,
            )
            value.update(offset=leaf["offset"], role=role, operand="pipeline")
        else:
            field = dict(op="row_column", offset=leaf["offset"], value=col)
            value = attribute(
                report, unit, current, field, role, rows, dictionary, catalog
            )
        if callback is not None:
            value["callback"] = callback
        reads.append(value)
        return value

    if expr["op"] == "append_rows":
        _, test, value = expr["children"]
        condition = read(test["children"][0]["children"][0], "condition")
        projection = read(value, "projection")
        require(
            "quantity" in condition and projection.get("kind") == "text",
            "ordered projection needs a numeric input and a text output",
        )
    elif expr["op"] == "set_sorted":
        _, key, case = expr["children"]
        require(read(key, "group_key").get("kind") == "text", "unknown status key")
        while case["op"] == "choose":
            test, yes, case = case["children"]
            if test["op"] in {"text_equals", "text_differs"}:
                token, field = test["children"]
                require(
                    read(field, "text_condition").get("kind") == "text",
                    "unverified text comparison",
                )
            else:
                parsed, _ = test["children"]
                field = read(parsed["children"][0], "numeric_condition")
                require(
                    "quantity" in field or field.get("kind") == "integer",
                    "unverified numeric condition",
                )
        if any(n["op"] == "opaque_string" for n in walk(expr)):
            result["gap"] = "unverified_codes"
    elif expr["op"] == "group_sorted":
        _, key, scaled, reducer = expr["children"]
        key_field = read(key, "group_key")
        require(key_field.get("kind") == "text", "expected a text group key")
        require(scaled["op"] == "divide_double", "missing grouped scaling")
        number, divisor = scaled["children"]
        require(
            number["op"] == "as_double"
            and number["children"][0]["op"] == "parse_int"
            and divisor["op"] == "decimal"
            and reducer["op"] in ("reduce_sum", "reduce_max", "reduce_min"),
            "invalid grouped number",
        )
        measure = read(number["children"][0]["children"][0], "measure")
        require("quantity" in measure, "missing grouped quantity")
        scale = float(divisor["value"])
        output = SCALES.get((measure["quantity"], measure["unit"], scale))
        result["conversion"] = dict(
            quantity=measure["quantity"],
            source=measure["unit"],
            divisor=divisor["value"],
            output=output,
            reducer=reducer["op"][7:],
        )
        if not output:
            result["gap"] = "unverified_scale"
    else:
        for stage in reversed(stages):
            _, callback = stage["children"]
            at, target = callback["offset"], callback["callee"]
            require(
                any(
                    h["offset"] == at and h["method"] == target
                    for h in unit.get("value_helpers", [])
                ),
                "unverified callback implementation",
            )
            root = report["returns"][target]["root"]
            role = "projection" if stage["op"] == "map_rows" else "condition"
            numeric = {
                n["children"][0]["offset"] for n in walk(root) if n["op"] == "parse_int"
            }
            picked = [n for n in walk(root) if n["op"] == "array_index"]
            require(picked, "missing callback column")
            for n in picked:
                field = read(n, role, at)
                if n["offset"] in numeric:
                    require(
                        "quantity" in field or field.get("kind") == "integer",
                        "unverified numeric input",
                    )
    return result


def verify_functions(report, rows, dictionary, catalog):
    verify_report(report)
    ordered_rows.verify_report(report)
    groups = []
    for unit in report["units"]:
        root = report["returns"].get(unit["entry"], {}).get("root")
        if root and root["op"] == "return_value":
            expr = root["children"][0]
            if expr["op"] == "set_sorted" and "state_codes" not in dictionary:
                continue
            if expr["op"] in ("join_text", "group_sorted", "set_sorted", "append_rows"):
                groups.append(
                    pipeline_reads(report, unit, expr, rows, dictionary, catalog)
                )
    return groups
