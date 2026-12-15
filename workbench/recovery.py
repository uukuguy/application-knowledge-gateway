"""Project static observations to review-only Logic IR. Never evaluate a recovered node."""

from collections import defaultdict, deque
import re

from akg.knowledge import digest
from .formula import formula, INFIX

SCHEMA = "akg.recovered-logic/1"
BLOCKERS = (
    "business_definition",
    "effective_window",
    "return_contract",
    "independent_verification",
    "permission_equivalence",
    "business_approval",
)
TYPE = re.compile(r"\[*(?:[BCDFIJSZ]|L[\w$/]+;)")
MISSING = "未恢复"


def walk(root, path=()):
    yield path, root
    for index, node in enumerate(root.get("children", [])):
        yield from walk(node, path + (index,))


def structure(node):
    """Offsets, site numbers, unit indices and display labels are revision-local."""
    item = {k: node[k] for k in ("op", "value", "callee", "book") if k in node}
    if "children" in node:
        item["children"] = [structure(n) for n in node["children"]]
    return item


def local_scope(report, unit):
    """Stop at the first other unit on each route, even through a private helper."""
    entries = {u["entry"] for u in report["units"]}
    by_caller = defaultdict(list)
    for i in unit["site_ids"]:
        by_caller[report["calls"][i]["caller"]].append(i)
    methods, sites, boundaries = set(), set(), []
    queue = deque([unit["entry"]])
    while queue:
        method = queue.popleft()
        if method in methods:
            continue
        methods.add(method)
        root = report["returns"].get(method, {}).get("root")
        consumed = (
            {node["site"] for _, node in walk(root) if "site" in node}
            if root
            else set()
        )
        for i in by_caller[method]:
            site = report["calls"][i]
            target = site["callee"]
            sites.add(i)
            if target in entries:
                boundaries.append(
                    dict(
                        entry=target,
                        caller=method,
                        site=i,
                        offset=site["offset"],
                        kind="value" if i in consumed else "possible",
                    )
                )
            elif target not in unit["anchors"]:
                queue.append(target)
    methods.update(h["method"] for h in unit.get("value_helpers", []))
    return methods, sites, boundaries


def origin(report, method):
    cls = report["classes"][method.split(".", 1)[0]]
    jar = report["artifacts"][cls["artifact"]]
    return dict(
        method=method,
        jar=jar["name"],
        jar_sha256=jar["sha256"],
        class_sha256=cls["sha256"],
    )


def query_text(row):
    def render(p):
        param = p["parameter"]
        return f"{p.get('field', p['column'])} {INFIX[p['op']]} " + (
            MISSING if param is None else f"参数 {param}"
        )

    if "table" not in row:
        return "查询来源待核"
    columns = "、".join(row.get("fields", row["columns"]))
    conditions = " 且 ".join(render(p) for p in row["predicates"])
    return f"{row.get('label', row['table'])} 取 {columns}，{conditions}"


def project(report, unit, revision, view):
    """One directly owned definition. Keep inherited rules in their producing units."""
    entry = unit["entry"]
    methods, sites, deps = local_scope(report, unit)
    origins = {m: origin(report, m) for m in sorted(methods)}
    clauses, gaps = [], []
    occurrences = defaultdict(int)
    calls = report["calls"]
    trees = {
        (t["method"], t["kind"]): t for t in view["trees"] if t["method"] in methods
    }

    def issue(kind, method, offset=None):
        row = dict(kind=kind, method=method, offset=offset)
        if row not in gaps:
            gaps.append(row)

    def add(kind, method, at, value, display, *, slot="", **loc):
        if type(at) is not int or not 0 <= at <= 65535:
            raise ValueError("missing rule offset")
        group = (method, kind, slot)
        index = occurrences[group]
        occurrences[group] += 1
        key = digest([entry, method, kind, slot, index])[:20]
        source = dict(method=method, offset=at, **loc)
        clauses.append(
            dict(id=key, kind=kind, source=source, value=value, text=display)
        )

    query = view["derived"].get("query", {})
    literal_positions = set()
    query_sites = set()
    for row in query.get("reads", []):
        if not set(row["path"]) <= sites or any(
            c["callee"] in {d["entry"] for d in deps}
            for c in (calls[i] for i in row["path"])
        ):
            continue
        site = row["site"]
        query_sites.add(site)
        method, at = row["method"], row["offset"]
        route = [calls[i]["callee"] for i in row["path"]]
        if "gap" in row:
            issue(row["gap"], method, at)
        if "literal" in row:
            literal_positions.add((method, row["literal"]))
        value = dict(route=route)
        if "table" in row:
            value.update(
                table=row["table"],
                columns=row["columns"],
                predicates=[
                    {key: p[key] for key in ("column", "op", "bind", "parameter")}
                    for p in row["predicates"]
                ],
            )
        add(
            "access",
            method,
            at,
            value,
            query_text(row),
            slot=digest(route),
            path=row["path"],
            literal=row.get("literal"),
        )
    for gap in query.get("gaps", []):
        issue(gap, entry)

    for i in sorted(sites):
        call = calls[i]
        if i in query_sites or call["callee"] not in unit["anchors"]:
            continue
        method = call["caller"]
        positions = report["argument_paths"][i] if "argument_paths" in report else []
        keys = [
            k
            for pos, kind, k in report["facts"].get(method, [])
            if kind == "string_argument" and pos in positions
        ]
        value = dict(anchor=call["callee"], keys=keys)
        text = call["callee"] + (" · " + "、".join(keys) if keys else "")
        add(
            "access", method, call["offset"], value, text, slot=call["callee"], path=[i]
        )
    for dep in deps:
        if dep["kind"] != "value":
            issue("unverified_dependency", dep["caller"], dep["offset"])
        add(
            "dependency",
            dep["caller"],
            dep["offset"],
            dict(entry=dep["entry"], kind=dep["kind"]),
            dep["entry"],
            slot=dep["entry"],
            site=dep["site"],
        )

    for pair in report.get("operand_sources", []):
        method = pair["method"]
        if method not in methods:
            continue
        for name in ("x", "y"):
            operand = pair[name]
            if not set(operand["path"]) <= sites:
                issue("unbound_operand", method, pair["offset"])
                continue
            data = dict(
                operand=name,
                column=operand["column"],
                key=operand["key"],
                route=[calls[i]["callee"] for i in operand["path"]],
                helper=operand.get("helper"),
                guarded="throw_if_null_or_nonpositive" in operand,
            )
            label = f"{name} 取列 {operand['column']}，关联键列 {operand['key']}"
            if data["guarded"]:
                label += "，空值或非正数中断"
            add(
                "operand",
                method,
                pair["offset"],
                data,
                label,
                slot=name,
                path=operand["path"],
                positions={
                    k: v
                    for k, v in operand.items()
                    if k not in ("path", "column", "key", "helper")
                },
            )
            if data["helper"]:
                origins.setdefault(data["helper"], origin(report, data["helper"]))

    for item in report.get("functions", {}).get("sites", []):
        if item["caller"] not in methods or item["status"] != "consumed":
            continue
        args = item.get("captures", [])
        value = dict(role=item["role"], target=item["target"], captures=args)
        captured = "，捕获入口参数 " + "、".join(map(str, args)) if args else ""
        add(
            "function",
            item["caller"],
            item["offset"],
            value,
            f"函数 @{item['offset']} 在 @{item['consumer']} 使用{captured}，目标为 {item['target']}",
            consumer=item["consumer"],
        )
    for method in sorted(methods):
        item = report["returns"].get(method, {})
        if "root" not in item:
            issue(item.get("gap", "missing_return"), method, item.get("offset"))
            continue
        root = item["root"]
        tree = trees.get((method, "return_expression"), dict(root=root))
        kind = "return" if method == entry else "helper"
        add(kind, method, root["offset"], structure(root), formula(tree))
        for path, node in walk(root):
            op = node["op"]
            if op in ("select_keys", "append_rows"):
                condition = node["children"][1]
                terms = (
                    condition["children"] if condition["op"] == "and" else [condition]
                )
                for index, term in enumerate(terms):
                    add(
                        "predicate",
                        method,
                        term["offset"],
                        structure(term),
                        formula(dict(root=term)),
                        slot=str(index),
                        node=list(path)
                        + [1]
                        + ([index] if condition["op"] == "and" else []),
                    )
            if (
                op == "opaque_string"
                and (method, node["offset"]) not in literal_positions
            ) or op == "static_field":
                issue(op, method, node["offset"])
            if (
                op in ("call", "static_call")
                and "site" not in node
                and node["callee"] not in methods
            ):
                issue("unresolved_call", method, node["offset"])
            if op != "choose":
                continue
            cond = node["children"][0]
            group = (
                "repair"
                if cond["op"] in ("is_null", "not_null", "is_empty")
                else "branch"
            )
            add(
                group,
                method,
                node["offset"],
                structure(node),
                formula(dict(root=node)),
                slot=".".join(map(str, path)),
                node=list(path),
            )

    for tree in view["trees"]:
        if tree["method"] in methods and tree["kind"] == "parse_fallback":
            add(
                "repair",
                tree["method"],
                tree["offset"],
                structure(tree["root"]),
                tree["formula"],
            )
    for gap in report["gaps"]:
        if gap.get("caller") in methods:
            issue(gap["kind"], gap["caller"], gap.get("offset"))
        elif "caller" not in gap:
            issue(gap["kind"], entry)
    for method in sorted(set(unit.get("possible_implementations", {})) & methods):
        issue("possible_dispatch", method)

    # A semantic fingerprint of the observed subset never establishes equivalence.
    parts = {c["id"]: c["value"] for c in clauses}
    if len(parts) != len(clauses):
        raise ValueError("ambiguous rule identity")
    desc = entry.split(":(", 1)[1]
    args, output = desc.split(")", 1)
    return dict(
        schema=SCHEMA,
        report=revision,
        entry=entry,
        parameters=TYPE.findall(args),
        result=output,
        scope=dict(effective=None, timezone=None, owner=None, authorization=None),
        clauses=clauses,
        origins=origins,
        dependencies=deps,
        gaps=gaps,
        observed=digest(parts),
        evidence=digest(origins),
        status="partial" if gaps else "observed",
        blockers=list(BLOCKERS),
        executable=False,
    )


def knowledge(ir):
    """A review card names the rule and its source, never a new business definition."""
    labels = {
        "access": "取数",
        "predicate": "入选条件",
        "operand": "列与关联",
        "repair": "修补",
        "branch": "分支",
        "return": "结果",
        "dependency": "下层单元",
        "helper": "辅助返回值",
        "function": "函数绑定",
    }
    return dict(
        schema="akg.recovered-card/1",
        report=ir["report"],
        entry=ir["entry"],
        observed=ir["observed"],
        status=ir["status"],
        executable=False,
        parameters=ir["parameters"],
        result=ir["result"],
        gaps=ir["gaps"],
        blockers=ir["blockers"],
        rules=[
            dict(
                id=c["id"],
                section=labels[c["kind"]],
                kind=c["kind"],
                text=c["text"],
                source=c["source"],
            )
            for c in ir["clauses"]
        ],
    )
