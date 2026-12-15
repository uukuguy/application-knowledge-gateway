"""Check synthetic nonnumeric roles separately from quantities and metric codes."""

from .metrics import require, resolve_row


def attribute(report, unit, call, leaf, role, rows, dictionary, catalog, **detail):
    path = call.get("path")
    require(
        path
        and call["site"] == path[0]
        and set(path) <= set(unit["site_ids"])
        and report["calls"][path[0]]["callee"] == call["callee"],
        "unbound list source",
    )
    row = resolve_row(
        report, unit["entry"], dict(source=call["offset"], path=path), rows["sources"]
    )
    col = leaf.get("value")
    require(
        row["encoding"] == "rows"
        and leaf.get("op") == "row_column"
        and type(col) is int
        and 0 <= col < len(row["columns"]),
        "unknown collection column",
    )
    attr = row["columns"][col]
    matches = [
        m
        for m in dictionary["attributes"]
        if m["key"] == row["key"] and m["column"] == col
    ]
    require(len(matches) == 1, "missing or ambiguous collection field")
    field = matches[0]
    require(
        type(field["column"]) is int
        and field["name"] == attr["name"]
        and len({x["name"] for x in row["columns"]}) == len(row["columns"])
        and field["object"] == row["object"]
        and field["field"] in catalog.get(row["object"], {}).get("fields", [])
        and field["kind"] == attr["kind"]
        and field["kind"] in ("text", "integer")
        and field["domain"] == attr["domain"]
        and isinstance(attr["domain"], str)
        and bool(attr["domain"]),
        "collection field contract mismatch",
    )
    return dict(
        term=field["object"],
        field=field["field"],
        code=field["code"],
        column=col,
        domain=field["domain"],
        kind=field["kind"],
        offset=leaf["offset"],
        path=path,
        role=role,
        **detail,
    )


def verify_sets(report, rows, dictionary, catalog):
    groups = []
    for unit in report["units"]:
        method = unit["entry"]
        root = report["returns"].get(method, {}).get("root")
        if (
            not root
            or root["op"] != "return_value"
            or root["children"][0]["op"] != "merge_keys"
        ):
            continue
        merge = root["children"][0]
        sources, member, out = merge["children"]
        call, key = member["children"]
        args = call["children"]
        source = args[0]
        helper = call["callee"]
        require(
            any(
                h["method"] == helper and h["offset"] == call["offset"]
                for h in unit.get("value_helpers", [])
            ),
            "unlinked collection helper",
        )
        selection = report["returns"][helper]["root"]["children"][0]
        require(
            selection["op"] == "select_keys"
            and member["op"] in ("contains", "not_contains")
            and sources["op"] == "list_sources"
            and sources["children"],
            "unverified set operation",
        )
        data, predicate, identifier = selection["children"]
        require(
            data["op"] == "parameter" and data["value"] == 0, "unbound source parameter"
        )

        def read(call, leaf, role, **details):
            return attribute(
                report, unit, call, leaf, role, rows, dictionary, catalog, **details
            )

        first = read(source, identifier, "filter_key")
        require(first["kind"] == "text", "expected a text set key")
        reads = [first]
        terms = predicate["children"] if predicate["op"] == "and" else [predicate]
        parameter_domains = {}
        for t in terms:
            left, right = t["children"]
            a, b = (left, right) if right["op"] == "parameter" else (right, left)
            require(
                b["op"] == "parameter" and 0 < b["value"] < len(args),
                "unbound set predicate",
            )
            external = args[b["value"]]
            require(external["op"] == "parameter", "computed parameter not supported")
            p = external["value"]
            numeric = a["op"] == "parse_int"
            leaf = a["children"][0] if numeric else a
            field = read(
                source,
                leaf,
                "predicate",
                op=t["op"],
                left="parameter" if b is left else "field",
                parameter=p,
                helper_parameter=b["value"],
            )
            require(
                field["kind"] == ("integer" if numeric else "text"),
                "collection field type mismatch",
            )
            require(
                parameter_domains.setdefault(p, field["domain"]) == field["domain"],
                "incompatible filter domains",
            )
            reads.append(field)
        result_domain = None
        for item in sources["children"]:
            lookup = read(item, key, "membership")
            output = read(item, out, "result")
            require(
                lookup["domain"] == first["domain"] and lookup["kind"] == "text",
                "incompatible collection keys",
            )
            if result_domain is None:
                result_domain = output["domain"]
            require(
                output["domain"] == result_domain and output["kind"] == "text",
                "incompatible result domains",
            )
            reads.extend([lookup, output])
        groups.append(
            dict(
                method=method,
                selector=call["offset"],
                offset=merge["offset"],
                reads=reads,
                membership=member["op"],
                result_domain=result_domain,
                ordered=True,
                unique=True,
            )
        )
    return groups
