"""Project anonymous column uses from bounded static return trees. No catalog lookups."""

from collections import defaultdict

from akg.knowledge import digest
from .operator_review import Ineligible, selector_shape
from .recovery import walk as walk_tree


def walk(root):
    for _, node in walk_tree(root):
        yield node


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def artifact(report, method):
    cls = report["classes"][method.split(".", 1)[0]]
    return report["artifacts"][cls["artifact"]]["sha256"]


def source_chain(report, method, source):
    """Check the exact reader-to-anchor path independently of the field vocabulary."""
    path = source["path"]
    require(
        path and all(type(i) is int and 0 <= i < len(report["calls"]) for i in path),
        "missing call path",
    )
    chain = [report["calls"][i] for i in path]
    first, last = chain[0], chain[-1]
    require(
        first["caller"] == method
        and first["offset"] == source["source"]
        and last["callee"] in report["anchors"]
        and all(a["callee"] == b["caller"] for a, b in zip(chain, chain[1:])),
        "broken call path",
    )
    return chain


def leaves(tree, role, *, row_arg=None, **detail):
    parsed = {
        id(node["children"][0]) for node in walk(tree) if node["op"] == "parse_int"
    }
    for node in walk(tree):
        if row_arg is not None and node["op"] == "array_index":
            array, index = node["children"]
            if (
                array["op"] != "parameter"
                or array["value"] != row_arg
                or index["op"] != "literal"
            ):
                continue
            column = index["value"]
        elif row_arg is None and node["op"] == "row_column":
            column = node["value"]
        else:
            continue
        yield dict(
            column=column,
            offset=node["offset"],
            role=role,
            parse="int32" if id(node) in parsed else "untyped",
            **detail,
        )


def table_reads(report, unit, expr):
    """Each returned leaf is scoped to one source expression, including helper arguments."""
    kind = expr["op"]
    if kind == "join_text":
        stage = expr["children"][0]
        stages = []
        while stage["op"] in ("map_rows", "filter_rows"):
            stages.append(stage)
            stage = stage["children"][0]
        for parent in reversed(stages):
            callback = parent["children"][1]
            target, at = callback["callee"], callback["offset"]
            matches = [
                s
                for s in report["functions"]["sites"]
                if s["caller"] == unit["entry"]
                and s["offset"] == at
                and s["status"] == "consumed"
                and s.get("target") == target
                and s["consumer"] == parent["offset"]
                and s["role"] + "_rows" == parent["op"]
            ]
            if len(matches) != 1:
                continue
            body = report["returns"][target].get("root")
            if body:
                role = "condition" if parent["op"] == "filter_rows" else "projection"
                for leaf in leaves(
                    body,
                    role,
                    row_arg=len(matches[0]["captures"]),
                    callback=at,
                    helper=target,
                ):
                    yield stage, leaf
    elif kind in ("group_sorted", "set_sorted", "append_rows"):
        source = expr["children"][0]
        roles = {
            "group_sorted": ("group_key", "measure"),
            "set_sorted": ("group_key", "condition"),
            "append_rows": ("condition", "projection"),
        }[kind]
        for role, part in zip(roles, expr["children"][1:3], strict=True):
            for leaf in leaves(part, role):
                yield source, leaf
    elif kind == "merge_keys":
        sources, member, result = expr["children"]
        call, key = member["children"]
        for source in sources["children"]:
            for part, role in ((key, "membership"), (result, "projection")):
                for leaf in leaves(part, role):
                    yield source, leaf
        helper = call["callee"]
        links = unit.get("value_helpers", [])
        if not any(
            h["method"] == helper and h["offset"] == call["offset"] for h in links
        ):
            return
        body = report["returns"][helper].get("root")
        if not body or body["op"] != "return_value":
            return
        select = body["children"][0]
        if select["op"] != "select_keys":
            return
        data, test, out = select["children"]
        if data["op"] == "parameter" and data["value"] == 0:
            for part, role in ((test, "condition"), (out, "filter_key")):
                for leaf in leaves(part, role, helper=helper, invoke=call["offset"]):
                    yield call["children"][0], leaf


def scalar_reads(expr, parsing=False):
    """Only split(..., -1) preserves trailing positions. Test reads stay distinct."""
    op = expr["op"]
    parts = expr.get("children", [])
    if op == "array_index":
        split, index = parts
        args = split.get("children", [])
        if (
            split["op"] == "split"
            and len(args) == 3
            and args[1]["op"] == "comma"
            and args[2]["op"] == "literal"
            and args[2]["value"] == -1
            and index["op"] == "literal"
        ):
            yield (
                args[0],
                dict(
                    column=index["value"],
                    offset=expr["offset"],
                    role="operand" if parsing else "read",
                    parse="int32" if parsing else "untyped",
                    encoding="comma_keep_empty",
                ),
            )
    elif op in ("call", "static_call"):
        if (
            parsing
            and expr.get("path")
            and expr["callee"].endswith(")Ljava/lang/String;")
        ):
            yield (
                expr,
                dict(
                    column=0,
                    offset=expr["offset"],
                    role="operand",
                    parse="int32",
                    encoding="scalar",
                ),
            )
    else:
        for i, child in enumerate(parts):
            yield from scalar_reads(
                child, op == "parse_int" or (parsing and op == "choose" and i > 0)
            )


def joined_reads(report, unit, expr):
    """The verified lookup and reduction patterns carry different integer widths."""
    for item in report.get("operand_sources", []):
        if item["method"] != unit["entry"]:
            continue
        reduction = item.get("kind") == "integer_reduction"
        for side in ("x", "y"):
            src = item[side]
            detail = dict(operand=side, operation_offset=item["offset"])
            if side == "y":
                detail.update(
                    helper=src["helper"], invoke=src["invoke"], put=src["put"]
                )
            yield (
                src,
                dict(column=src["key"], role="lookup_key", parse="untyped", **detail),
            )
            yield (
                src,
                dict(
                    column=src["column"],
                    role="operand",
                    parse="int32" if reduction or side == "y" else "int64",
                    **detail,
                ),
            )
        if (
            expr["op"] == "select_set"
            and expr["children"][0]["offset"] == item["offset"]
        ):
            for leaf in leaves(expr["children"][1], "projection"):
                yield item["x"], leaf


def project(report, revision):
    """Caller binds the revision to a replayed or locally stored report."""
    calls = report["calls"]
    readers, gaps, selectors = {}, [], []
    for unit in report["units"]:
        method = unit["entry"]
        root = report["returns"].get(method, {}).get("root")
        if (
            not root
            or root["op"] != "return_value"
            or unit.get("possible_implementations")
        ):
            gaps.append(dict(entry=method, reason="unresolved_return_or_dispatch"))
            continue
        expr = root["children"][0]
        group = dict(
            method=method, kind=expr["op"], offset=expr.get("offset"), reads=[]
        )
        pending = {
            i
            for i in unit["site_ids"]
            if calls[i]["caller"] == method
            and calls[i]["callee"] not in unit["dependencies"]
        }

        def record(src, read):
            path = src.get("path")
            if not path or len(path) < 2 or not set(path) <= set(unit["site_ids"]):
                return
            if "site" in src:
                require(
                    src["site"] == path[0]
                    and src["callee"] == calls[path[0]]["callee"],
                    "different reader site",
                )
            source = src.get("source", src.get("offset"))
            chain = source_chain(report, method, dict(source=source, path=path))
            column = read["column"]
            require(type(column) is int and column >= 0, "invalid position")
            reader = chain[0]["callee"]
            # Parameterized readers may select different sources at each call site.
            scope = dict(
                method=reader,
                anchor=chain[-1]["callee"],
                reader_sha256=artifact(report, reader),
                adapter_sha256=artifact(report, chain[-1]["caller"]),
                sites=path[1:] if ":()" in reader else path,
                encoding=read.get("encoding", "rows"),
            )
            key = digest([revision, scope])
            bucket = readers.setdefault(
                key, dict(ref=key, **scope, columns=defaultdict(list))
            )
            detail = dict(read, entry=method, path=path, source=source)
            if detail not in bucket["columns"][column]:
                bucket["columns"][column].append(detail)
                group["reads"].append(dict(detail, reader=key))
            pending.discard(path[0])

        for src, leaf in table_reads(report, unit, expr):
            record(src, leaf)
        for src, leaf in joined_reads(report, unit, expr):
            record(src, leaf)
        for src, leaf in scalar_reads(expr):
            record(src, leaf)
        if pending:
            gaps.append(
                dict(entry=method, reason="unresolved_source", sites=sorted(pending))
            )
        if not group["reads"] and not pending:
            gaps.append(
                dict(
                    entry=method,
                    reason="no_direct_column",
                    dependencies=unit["dependencies"],
                )
            )
        try:
            _, predicate, condition, output, _, _ = selector_shape(
                report, unit, dict(pipelines=[group])
            )
        except Ineligible:
            continue
        selectors.append(
            dict(
                entry=method,
                reader=condition["reader"],
                predicate=predicate["op"],
                condition=condition["column"],
                projection=output["column"],
                path=condition["path"],
                offset=predicate["offset"],
            )
        )
    for reader in readers.values():
        reader["columns"] = [
            dict(position=i, uses=uses) for i, uses in sorted(reader["columns"].items())
        ]
    return dict(
        schema="akg.reader-usage/1",
        report=revision,
        package=report["package_sha256"],
        readers=list(readers.values()),
        selector_shapes=selectors,
        gaps=gaps,
        semantics_verified=False,
        executable=False,
        published=False,
    )


def panels(report, revision):
    """Only display cross-entry uses inside the same stored scan. No inferred field names."""
    if (
        not report.get("returns")
        or not report.get("package_sha256")
        or "query" in report
        or digest(report) != revision
    ):
        return {}
    try:
        review = project(report, revision)
    except (
        KeyError,
        IndexError,
        AttributeError,
        ValueError,
        TypeError,
        RecursionError,
    ):
        # An old scan may have no usable column provenance. Never try another revision.
        return {}
    if not review["readers"]:
        return {}
    entries = {
        u["entry"]: dict(
            report=revision, readers=[], shapes=[], gaps=[], executable=False
        )
        for u in report["units"]
    }
    for gap in review["gaps"]:
        entries[gap["entry"]]["gaps"].append(gap["reason"])
    for shape in review["selector_shapes"]:
        entries[shape["entry"]]["shapes"].append(shape)
    for reader in review["readers"]:
        consumers = defaultdict(list)
        for column in reader["columns"]:
            uses = column["uses"]
            by_entry = defaultdict(list)
            for item in uses:
                by_entry[item["entry"]].append(item)
            for method, own in by_entry.items():
                related = []
                for item in uses:
                    if item["entry"] != method:
                        related.append(item)
                        if len(related) == 12:
                            break
                consumers[method].append(
                    dict(
                        position=column["position"],
                        own=own,
                        related=related,
                        more=len(uses) - len(own) - len(related),
                    )
                )
        for method, cols in consumers.items():
            entries[method]["readers"].append(
                dict(
                    ref=reader["ref"],
                    method=reader["method"],
                    anchor=reader["anchor"],
                    encoding=reader["encoding"],
                    columns=cols,
                    other_positions=sorted(
                        {c["position"] for c in reader["columns"]}
                        - {c["position"] for c in cols}
                    ),
                )
            )
    return entries
