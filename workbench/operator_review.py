"""Separate re-usable row logic from transport, UI formatting and the application's entry point."""

from akg.knowledge import digest
from .recovery import structure
from .selector_boundary import SEPARATORS

SCHEMA = "akg.operator-candidate/2"


class Ineligible(ValueError):
    pass


def require(condition, reason="unsupported_shape"):
    if not condition:
        raise Ineligible(reason)


def only(nodes):
    require(len(nodes) == 1, "ambiguous_binding")
    return nodes[0]


def children(node, op, count):
    require(node.get("op") == op and len(node.get("children", ())) == count)
    return node.get("children", [])


def number(node, op):
    children(node, op, 0)
    require(type(node["value"]) is int)
    return node["value"]


def column(root, index):
    array, i = children(root, "array_index", 2)
    require(number(array, "parameter") == index)
    return number(i, "literal")


def bound_fields(check, entry):
    require(check and "pipelines" in check, "missing_fields")
    group = only([p for p in check["pipelines"] if p["method"] == entry])
    require(not group.get("gap") and len(group["reads"]) == 2, "missing_fields")
    return group


def ordered(report, entry, result, check):
    """An enhanced-for loop over a single reader with an unconditional list return."""
    require(entry.endswith(":(I)Ljava/util/List;"), "outside_selected_signature")
    proof = report.get("ordered_rows", {})
    loop = proof.get("patterns", {}).get(entry)
    require(proof.get("schema") == "akg.ordered-rows/1" and loop)
    source, predicate, output = children(result, "append_rows", 3)
    require(
        predicate["op"] in ("eq", "ge", "gt", "le", "lt", "ne"), "unsupported_predicate"
    )
    parse, parameter = children(predicate, predicate["op"], 2)
    (operand,) = children(parse, "parse_int", 1)
    group = bound_fields(check, entry)
    require(group["kind"] == "append_rows" and group["offset"] == result["offset"])
    measure = only([v for v in group["reads"] if v["role"] == "condition"])
    identifier = only([v for v in group["reads"] if v["role"] == "projection"])
    require(
        source["offset"] == loop["source"]
        and result["offset"] == loop["insert"]
        and predicate["offset"] == loop["test"]
        and number(parameter, "parameter") == 0
        and number(operand, "row_column") == measure["column"] == loop["column"]
        and number(output, "row_column") == identifier["column"] == loop["key"]
        and operand["offset"] == measure["offset"] == loop["read"]
        and output["offset"] == identifier["offset"] == loop["project"]
        and measure["path"] == identifier["path"] == source.get("path")
        and identifier["column"] != measure["column"],
        "field_scope",
    )
    return source, predicate, measure, identifier, dict(loop=loop)


def streamed(report, entry, result, check):
    require(entry.endswith(":(I)Ljava/lang/String;"), "outside_selected_signature")
    mapped, delimiter = children(result, "join_text", 2)
    # The joining symbol belongs to presentation. The operator returns the
    # ordered map output before collecting it into application-specific text.
    require(delimiter.get("op") in SEPARATORS, "unverified_join")
    children(delimiter, delimiter["op"], 0)
    filtered, project = children(mapped, "map_rows", 2)
    require(filtered["op"] == "filter_rows", "missing_filter")
    source, test = children(filtered, "filter_rows", 2)
    captured, row = children(test, "callback", 2)
    require(number(captured, "parameter") == 0)
    children(row, "current_row", 0)
    (output_row,) = children(project, "callback", 1)
    children(output_row, "current_row", 0)
    path = source["path"]
    sites = [s for s in report["functions"]["sites"] if s["caller"] == entry]
    require(len(sites) == 2, "ambiguous_binding")
    group = bound_fields(check, entry)

    def callback(node, parent, role, field_role, captures):
        site = only([s for s in sites if s.get("role") == role])
        require(
            site["status"] == "consumed"
            and site["offset"] == node["offset"]
            and site["consumer"] == parent["offset"]
            and site["target"] == node["callee"]
            and site["captures"] == captures,
            "unverified_callback",
        )
        field = only([r for r in group["reads"] if r["role"] == field_role])
        require(
            field["path"] == path and field["callback"] == site["offset"], "field_scope"
        )
        (body,) = children(report["returns"][site["target"]]["root"], "return_value", 1)
        return body, field

    condition, measure = callback(test, filtered, "filter", "condition", [0])
    output, identifier = callback(project, mapped, "map", "projection", [])
    predicate, yes, no = children(condition, "choose", 3)
    require(
        number(yes, "literal") == 1 and number(no, "literal") == 0, "inverted_predicate"
    )
    require(
        predicate["op"] in ("eq", "ge", "gt", "le", "lt", "ne"), "unsupported_predicate"
    )
    parse, parameter = children(predicate, predicate["op"], 2)
    (operand,) = children(parse, "parse_int", 1)
    require(
        column(operand, 1) == measure["column"]
        and number(parameter, "parameter") == 0
        and column(output, 0) == identifier["column"]
        and identifier["column"] != measure["column"],
        "field_scope",
    )
    return (
        source,
        predicate,
        measure,
        identifier,
        dict(callbacks=sites),
        [condition, output],
    )


def selector_shape(report, unit, check):
    """Check consumption and column positions before requiring semantic field roles."""
    entry = unit["entry"]
    require(not unit["dependencies"], "requires_other_units")
    require(not unit.get("possible_implementations"), "unresolved_dispatch")
    root = report["returns"].get(entry, {}).get("root", {})
    require(root, "unresolved_return")
    (result,) = children(root, "return_value", 1)
    if result["op"] in {"fold_add", "fold_subtract", "group_sorted"}:
        raise Ineligible("aggregation")
    if result["op"] in {"merge_keys", "select_set"}:
        raise Ineligible("set_membership")
    if result["op"] == "set_sorted":
        raise Ineligible("keyed_update")
    if result["op"] == "join_text" and entry.endswith(":()Ljava/lang/String;"):
        raise Ineligible("formatting")
    if result["op"] == "append_rows":
        source, predicate, measure, identifier, evidence = ordered(
            report, entry, result, check
        )
        nodes = [root]
    else:
        source, predicate, measure, identifier, evidence, nodes = streamed(
            report, entry, result, check
        )
        nodes.insert(0, root)
    (receiver,) = children(source, "call", 1)
    children(receiver, "receiver", 0)
    path = source["path"]
    require(
        path
        and set(path) <= set(unit["site_ids"])
        and len(unit["anchors"]) == 1
        and report["calls"][path[-1]]["callee"] == unit["anchors"][0],
        "anchor_mismatch",
    )
    return source, predicate, measure, identifier, evidence, nodes


def projection(report, unit, check):
    """Match a consumed, single-reader, single-parameter predicate and a column projection."""
    entry = unit["entry"]
    source, predicate, measure, identifier, evidence, nodes = selector_shape(
        report, unit, check
    )
    path = source["path"]
    require(
        identifier.get("kind") == "text"
        and identifier["term"] == measure["term"]
        and measure.get("quantity")
        and measure.get("unit"),
        "unverified_roles",
    )
    # Neither the bus call nor joining with a delimiter belongs in this operator.
    spec = dict(
        kind="filter_project_integer",
        object=identifier["term"],
        input=dict(quantity=measure["quantity"], unit=measure["unit"], type="int32"),
        operation=predicate["op"],
        output=dict(type="text", domain=identifier["domain"]),
        ordered=True,
        duplicates="preserve",
    )
    # Same predicate and output type can project distinct identifiers. Bind each
    # semantic role separately. Physical positions and code belong to its version.
    roles = {
        field["role"]: {k: field[k] for k in ("term", "code", "field")}
        for field in (measure, identifier)
    }
    operator = digest([spec, roles])
    proof = dict(
        report=check["report"],
        package=report["package_sha256"],
        entry=entry,
        source=source["callee"],
        path=path,
        anchor=unit["anchors"][0],
        check=check["revision"] if "revision" in check else digest(check),
        fields=[measure, identifier],
        **evidence,
        offset=predicate["offset"],
        implementation=digest([structure(item) for item in nodes]),
    )
    return dict(
        schema=SCHEMA,
        definition=spec,
        roles=roles,
        calculation=digest(spec),
        operator=operator,
        evidence=proof,
        revision=digest([SCHEMA, operator, proof]),
        executable=False,
        published=False,
    )


def review(report, unit, check):
    """Return the screening reason for this revision, with no execution binding."""
    try:
        item = projection(report, unit, check)
    except Ineligible as exc:
        return dict(reason=str(exc), executable=False)
    return dict(
        reason="eligible",
        operator=item["operator"],
        candidate=item["revision"],
        definition=item["definition"],
        roles=item["roles"],
        executable=False,
    )
