"""Bounded read projections. AKG relations remain a graph, including parallel field edges."""

from collections import Counter, defaultdict, deque
from contextlib import closing
from threading import Lock

from .graph import stored_graph
from .business_review import review_sheet
from . import operator_index

KINDS = ("jar", "tool", "unit", "model")
DEPENDENCIES = {"jar": "jar_calls", "tool": "operator_input", "unit": "returns_to"}
WING = 6
LINEAGE_COL_SIZE = 8
OVERVIEW = 18
PAGE = 12


def dependency_ends(edge):
    """Return dependent, prerequisite without changing the recorded evidence edge."""
    if edge["relation"] == "jar_calls":
        return edge["source"], edge["target"]
    return edge["target"], edge["source"]


def dependency_heights(dependents, prerequisites):
    """Higher-level concepts first. Leave cyclic groups tied rather than inventing an order."""
    remaining = {node: len(items) for node, items in prerequisites.items() if items}
    queue = deque(node for node in dependents if node not in remaining)
    heights = {}
    while queue:
        node = queue.popleft()
        for parent in dependents.get(node, ()):
            remaining[parent] -= 1
            if not remaining[parent]:
                heights[parent] = 1 + max(heights.get(i, 0) for i in prerequisites[parent])
                queue.append(parent)
    return heights


def page_of(rows, number, size):
    pages = max(1, (len(rows) + size - 1) // size)
    number = min(number, pages - 1)
    return {
        "total": len(rows),
        "pages": pages,
        "page": number,
        "items": rows[number * size : (number + 1) * size],
    }


def lineage_page(rows, linked, number, focus_page):
    """Show the expanded focus block first, keeping its nearby filler rows."""
    count = sum(i in linked for i in rows)
    size = max(LINEAGE_COL_SIZE, count)
    remaining = max(0, len(rows) - size)
    pages = 1 + (remaining + LINEAGE_COL_SIZE - 1) // LINEAGE_COL_SIZE
    slot = min(focus_page, pages - 1)
    number = min(number, pages - 1)
    # The old page selects the neighbours only. Pager indices always refer
    # to the new order, so advancing from the focus page visits each row once.
    start = min(slot * LINEAGE_COL_SIZE, remaining)
    if number == 0:
        items = rows[:count] + rows[count + start : start + size]
    else:
        others = rows[count : count + start] + rows[start + size :]
        offset = (number - 1) * LINEAGE_COL_SIZE
        items = others[offset : offset + LINEAGE_COL_SIZE]
    return dict(total=len(rows), pages=pages, page=number, items=items)


def column_matches(edge, column):
    return (edge.get("mapping") or {}).get("column") == column or column in edge.get("catalog_fields", ()) or any(m["code"] == column for group in ("metrics", "attributes") for m in edge.get(group, ()))


def summary(n):
    result = {
        k: n[k]
        for k in (
            "id",
            "kind",
            "label",
            "code",
            "scope",
            "version",
            "revision",
            "contract",
            "candidate",
            "catalog_ref",
            "catalog_origin",
            "catalog_fields",
            "group",
            "group_source",
            "origin",
            "module",
            "namespace",
            "operator_kind",
            "entry",
            "report",
            "jar_id",
            "path",
            "path_source",
            "sha256",
            "tool_count",
            "draft",
            "question",
            "unknowns",
        )
        if k in n
    }
    if n.get("derived"):
        result["scan_index"] = n["derived"]["candidate"]
        result["scan_entry"] = n["derived"]["entry"]
        if assessment := n["derived"].get("discovery_review"):
            result["discovery_grade"] = assessment["grade"]
    if "tool" in n:
        result.update(static=bool(n["tool"]["lineage"]), revision=n["tool"]["revision"])
    if "modules" in n:
        result["module_count"] = len(n["modules"])
    if n.get("logic_ir"):
        result["fields"] = len(n["logic_ir"]["mappings"])
        result["has_ir"] = True
    return result


def keywords(node):
    ir = node.get("logic_ir") or {}
    tool = node.get("tool") or {}
    return " ".join(
        [
            node["label"],
            node["code"],
            node.get("path", ""),
            node.get("entry", ""),
            node.get("group", ""),
            node.get("origin", ""),
            node.get("module", ""),
            node.get("namespace", ""),
            node.get("question", ""),
            node.get("revision", ""),
            tool.get("revision", ""),
            (tool.get("lineage") or {}).get("anchor", ""),
            (tool.get("lineage") or {}).get("jar_path", ""),
            *(rule["name"] for rule in ir.get("rules", [])),
        ]
    ).casefold()


class Projection:
    def __init__(self, graph, scope="all"):
        # Scope is anchored in units. Do not walk through shared tools/models to other units.
        allowed = {
            n["id"]
            for n in graph["nodes"]
            if n["kind"] == "unit" and (scope == "all" or n["scope"] == scope)
        }
        reports = {n["derived"]["report"] for n in graph["nodes"]
                   if n["id"] in allowed and n.get("derived", {}).get("report")}
        for e in graph["edges"]:
            if e["relation"] == "jar_calls" and e.get("report") in reports:
                allowed.update((e["source"], e["target"]))
            if e["relation"] in ("describe", "propose") and e["target"] in allowed:
                allowed.add(e["source"])
            elif e["relation"] in ("candidate", "mapping") and e["source"] in allowed:
                allowed.add(e["target"])
        for e in graph["edges"]:
            if e["relation"] == "static" and e["target"] in allowed:
                allowed.add(e["source"])
        self.nodes = {n["id"]: n for n in graph["nodes"] if n["id"] in allowed}
        self.distillation = operator_index.collect(self.nodes.values())
        self.edges = []
        self.incident = defaultdict(list)
        self.terms = {key: [keywords(n)] for key, n in self.nodes.items()}
        for e in graph["edges"]:
            a, b = e["source"], e["target"]
            if e["relation"] == "jar_calls" and e.get("report") and e["report"] not in reports:
                continue
            if a not in allowed or b not in allowed:
                continue
            self.edges.append(e)
            for key in (a, b):
                self.incident[key].append(e)
                if e.get("catalog_basis"):
                    self.terms[key].extend(m["code"].casefold() for group in ("metrics","attributes") for m in e.get(group, []))
                    model = self.nodes[b]
                    self.terms[key].append(" ".join([model["label"], model["code"], *e["catalog_fields"]]).casefold())
                if "mapping" in e:
                    m = e["mapping"]
                    self.terms[key].append(
                        (m["model"] + "." + m["column"] + " " + m["field"]).casefold()
                    )
        self.terms = {k: " ".join(v) for k, v in self.terms.items()}
        self.unit_groups = defaultdict(list)
        self.jar_modules = defaultdict(lambda: defaultdict(list))
        self.jar_tools = defaultdict(list)
        self.jar_units = defaultdict(set)
        self.tool_units = defaultdict(list)
        self.tool_jars = defaultdict(list)
        self.unit_tools = defaultdict(list)
        self.unit_jars = defaultdict(list)
        self.dependents = defaultdict(list)
        self.prerequisites = defaultdict(list)
        self.unit_models = defaultdict(list)
        self.model_units = defaultdict(list)
        self.model_writers = defaultdict(list)
        self.model_readers = defaultdict(list)
        self.model_namespaces = defaultdict(list)
        self.tool_providers = defaultdict(list)

        for nid, n in self.nodes.items():
            if n["kind"] == "unit":
                self.unit_groups[n.get("group") or "默认分组"].append(nid)
            elif n["kind"] == "tool":
                self.tool_providers[n["code"]].append(nid)
            elif n["kind"] == "model":
                self.model_namespaces[n.get("namespace") or "默认模型域"].append(nid)

        for e in self.edges:
            a, b, rel = e["source"], e["target"], e["relation"]
            if rel == "static":
                if a not in self.tool_jars[b]:
                    self.tool_jars[b].append(a)
                if b not in self.jar_tools[a]:
                    self.jar_tools[a].append(b)
                mod = e.get("module") or self.nodes[b].get("module") or "默认模块"
                if b not in self.jar_modules[a][mod]:
                    self.jar_modules[a][mod].append(b)
            elif rel in ("describe", "propose"):
                if b not in self.tool_units[a]:
                    self.tool_units[a].append(b)
                if a not in self.unit_tools[b]:
                    self.unit_tools[b].append(a)
            elif rel in DEPENDENCIES.values():
                a, b = dependency_ends(e)
                if a not in self.dependents[b]:
                    self.dependents[b].append(a)
                if b not in self.prerequisites[a]:
                    self.prerequisites[a].append(b)
            elif rel in ("mapping", "candidate"):
                if b not in self.unit_models[a]:
                    self.unit_models[a].append(b)
                if a not in self.model_units[b]:
                    self.model_units[b].append(a)
                m = e.get("mapping")
                if e.get("catalog_basis"):
                    continue
                if rel == "candidate" or (m and m["role"] == "output"):
                    if a not in self.model_writers[b]:
                        self.model_writers[b].append(a)
                elif m and m["role"] == "input":
                    if a not in self.model_readers[b]:
                        self.model_readers[b].append(a)

        self.heights = dependency_heights(self.dependents, self.prerequisites)
        for jar_id, mods in self.jar_modules.items():
            for tids in mods.values():
                for tid in tids:
                    for uid in self.tool_units.get(tid, ()):
                        self.jar_units[jar_id].add(uid)
                        if jar_id not in self.unit_jars[uid]:
                            self.unit_jars[uid].append(jar_id)

        self.has_explicit_groups = any(
            self.nodes[nid].get("group_source") == "explicit"
            for nid, n in self.nodes.items()
            if n["kind"] == "unit"
        )
        self.counts = Counter(n["kind"] for n in self.nodes.values())
        self.small = (
            len(allowed) <= OVERVIEW and max(self.counts.values(), default=0) <= WING
        )
        self.default = max(
            (
                n["id"]
                for n in self.nodes.values()
                if n["kind"] == "unit" and (self.small or n["scope"] == "draft")
            ),
            key=lambda i: self.heights.get(i, 0),
            default=next(iter(self.nodes), None),
        )

    def _group_units(self, unit_ids, limit_groups=8, limit_items=6):
        by_group = defaultdict(list)
        for uid in unit_ids:
            u = self.nodes[uid]
            by_group[u.get("group") or "默认分组"].append(uid)
        ordered = sorted(by_group.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        return [
            {
                "group": grp,
                "count": len(ids),
                "items": [summary(self.nodes[i]) for i in ids[:limit_items]],
            }
            for grp, ids in ordered[:limit_groups]
        ]

    def _lineage_distances(self, center, allowed, *, role="", column=""):
        """Rank before paging. Never turn around at a shared tool, model or caller."""
        if center not in allowed:
            return {}, {}
        distances = {center: 0}
        levels = {}
        unit_focus = self.nodes[center]["kind"] == "unit"
        jar_focus = self.nodes[center]["kind"] == "jar"
        dependency = DEPENDENCIES.get(self.nodes[center]["kind"])
        for forward in (False, True):
            seen = {center}
            queue = deque([(center, 0)])
            while queue:
                current, depth = queue.popleft()
                for edge in self.incident[current]:
                    if edge["relation"] in ("jar_calls", "operator_input") and edge["relation"] != dependency:
                        continue
                    if jar_focus and current != center and edge["relation"] == "static":
                        continue
                    outgoing = forward
                    if unit_focus and edge["relation"] not in DEPENDENCIES.values():
                        # Include each unit's own resources without passing through
                        # shared resources to otherwise unrelated units.
                        outgoing = edge["relation"] in ("mapping", "candidate")
                    if edge["source" if outgoing else "target"] != current:
                        continue
                    other = edge["target" if outgoing else "source"]
                    if other not in allowed or other in seen:
                        continue
                    if edge["relation"] in ("mapping", "candidate"):
                        if role and (edge.get("mapping") or {}).get("role") != role:
                            continue
                        if column and not column_matches(edge, column):
                            continue
                    if edge["relation"] == dependency:
                        dependent, _ = dependency_ends(edge)
                        direction = "upstream" if other == dependent else "downstream"
                        levels.setdefault(other, {})[direction] = depth + 1
                    seen.add(other)
                    distances[other] = min(distances.get(other, depth + 1), depth + 1)
                    queue.append((other, depth + 1))
        return distances, levels

    def _lineage_view(
        self,
        center,
        *,
        jar_page=0,
        tool_page=0,
        unit_page=0,
        model_page=0,
        focus_pages=None,
        only_linked=False,
        group="",
        module="",
        namespace="",
        origin="",
        role="",
        column="",
    ):
        # 1. Determine base pool filtered by optional slice selectors
        unit_pool = [nid for nid, n in self.nodes.items() if n["kind"] == "unit"]
        if group:
            unit_pool = [u for u in unit_pool if (self.nodes[u].get("group") or "默认分组") == group]
        if origin:
            unit_pool = [u for u in unit_pool if self.nodes[u].get("origin") == origin]

        if module:
            tool_pool = [
                nid for nid, n in self.nodes.items() if n["kind"] == "tool" and n.get("module") == module
            ]
        else:
            tool_pool = [nid for nid, n in self.nodes.items() if n["kind"] == "tool"]

        if namespace:
            model_pool = [
                nid
                for nid, n in self.nodes.items()
                if n["kind"] == "model" and (n.get("namespace") or "默认模型域") == namespace
            ]
        else:
            model_pool = [nid for nid, n in self.nodes.items() if n["kind"] == "model"]

        has_slice = bool(group or origin or module or namespace or role or column)
        if has_slice:
            # Start from filtered units (or filtered tools/models) and link cohesively
            allowed_units = set(unit_pool)
            if module:
                mod_units = {u for t in tool_pool for u in self.tool_units.get(t, ())}
                allowed_units &= mod_units
            if namespace or role or column:
                allowed_model_set = set(model_pool)
                m_units = set()
                for uid in allowed_units:
                    for e in self.incident[uid]:
                        if e["relation"] in ("mapping", "candidate") and e["source"] == uid and e["target"] in allowed_model_set:
                            m = e.get("mapping")
                            if role and (not m or m["role"] != role):
                                continue
                            if column and not column_matches(e, column):
                                continue
                            m_units.add(uid)
                allowed_units &= m_units
            allowed_tools = {t for u in allowed_units for t in self.unit_tools.get(u, ())}
            if module:
                allowed_tools &= set(tool_pool)
            allowed_jars = {j for t in allowed_tools for j in self.tool_jars.get(t, ())}
            allowed_models = {
                e["target"]
                for u in allowed_units
                for e in self.incident[u]
                if e["relation"] in ("mapping", "candidate")
                and e["source"] == u
                and e["target"] in set(model_pool)
                and (not role or (e.get("mapping") or {}).get("role") == role)
                and (not column or column_matches(e, column))
            }
        else:
            allowed_jars = {nid for nid, n in self.nodes.items() if n["kind"] == "jar"}
            allowed_tools = set(tool_pool)
            allowed_units = set(unit_pool)
            allowed_models = set(model_pool)

        distances, levels = self._lineage_distances(
            center, allowed_jars | allowed_tools | allowed_units | allowed_models,
            role=role, column=column,
        )
        linked = set(distances)
        if only_linked and linked:
            allowed_jars &= linked
            allowed_tools &= linked
            allowed_units &= linked
            allowed_models &= linked

        def rank(i):
            level = levels.get(i)
            if level and "downstream" not in level:
                # Farthest dependents first, direct dependents next to the focus.
                return -level["upstream"]
            return distances.get(i, float("inf"))

        def col_sort(ids):
            return sorted(
                ids,
                key=lambda i: (
                    rank(i),
                    -self.heights.get(i, 0),
                    self.nodes[i].get("operator_kind") != "calculation",
                    self.nodes[i]["label"].casefold(),
                    i,
                ),
            )

        page_nums = {"jar": jar_page, "tool": tool_page, "unit": unit_page, "model": model_page}
        pools = {
            "jar": col_sort(allowed_jars),
            "tool": col_sort(allowed_tools),
            "unit": col_sort(allowed_units),
            "model": col_sort(allowed_models),
        }
        columns_out = {}
        shown_ids = []
        for k in KINDS:
            part = lineage_page(pools[k], linked, page_nums[k], (focus_pages or {}).get(k, 0))
            shown_ids.extend(part["items"])
            columns_out[k] = {
                "total": part["total"],
                "page": part["page"],
                "pages": part["pages"],
                "items": part["items"],
            }
        shown_set = set(shown_ids)
        vis_edges = []
        for e in self.edges:
            if e["relation"] not in DEPENDENCIES.values() and e["source"] in shown_set and e["target"] in shown_set:
                if e["relation"] in ("candidate", "mapping"):
                    m = e.get("mapping")
                    if role and (not m or m["role"] != role):
                        continue
                    if column and not column_matches(e, column):
                        continue
                vis_edges.append(e)

        explicit_groups = sorted(
            {
                self.nodes[nid]["group"]
                for nid, n in self.nodes.items()
                if n["kind"] == "unit" and n.get("group_source") == "explicit"
            }
        )
        all_modules = sorted(
            {
                n.get("module")
                for n in self.nodes.values()
                if n["kind"] == "tool" and n.get("module")
            }
        )
        all_namespaces = sorted(self.model_namespaces)
        return {
            "mode": "lineage",
            "columns": columns_out,
            "nodes": [summary(self.nodes[i]) for i in shown_ids],
            "edges": vis_edges,
            "linked_ids": sorted(linked),
            "unit_levels": {i: levels[i] for i in shown_ids if i in levels and i in allowed_units},
            "tool_levels": {i: levels[i] for i in shown_ids if i in levels and i in allowed_tools},
            "jar_levels": {i: levels[i] for i in shown_ids if i in levels and i in allowed_jars},
            "only_linked": bool(only_linked),
            "filters": {
                "groups": explicit_groups,
                "modules": all_modules[:40],
                "namespaces": all_namespaces[:40],
            },
        }

    def _catalog_view(self):
        """CAPSTONE TheBrain-aligned 3-pillar directory tree + cross-dimension jump index."""
        cat_nodes = {}
        children = {}
        jumps = defaultdict(list)

        def put(node_obj):
            cat_nodes[node_obj["id"]] = node_obj

        def add_child(pid, cid):
            children.setdefault(pid, [])
            if cid not in children[pid]:
                children[pid].append(cid)

        unit_ids = sorted(
            [nid for nid, n in self.nodes.items() if n["kind"] == "unit"],
            key=lambda i: (
                0 if self.nodes[i].get("origin") == "distilled" else 1 if self.nodes[i].get("origin") == "authored" else 2,
                self.nodes[i]["label"].casefold(),
            ),
        )
        jar_ids = sorted(
            [nid for nid, n in self.nodes.items() if n["kind"] == "jar"],
            key=lambda jid: (-len(self.jar_units.get(jid, ())), self.nodes[jid]["label"].casefold()),
        )
        tool_ids = [nid for nid, n in self.nodes.items() if n["kind"] == "tool"]
        model_ids = [nid for nid, n in self.nodes.items() if n["kind"] == "model"]

        # Mirror real entities with summary metadata + tree node kinds
        for nid, n in self.nodes.items():
            put(summary(n))

        root_id = "root:akg"
        put(
            {
                "id": root_id,
                "kind": "root",
                "label": "应用知识库",
                "code": f"{len(unit_ids)} 单元",
                "scope": "knowledge",
            }
        )

        # Pillar 1: Business Knowledge Units (flat unless explicit groups exist)
        hub_units = "hub:units"
        put(
            {
                "id": hub_units,
                "kind": "hub",
                "dimension": "unit",
                "label": "业务知识单元",
                "code": f"{len(unit_ids)} 项",
            }
        )
        add_child(root_id, hub_units)

        if self.has_explicit_groups:
            explicit_buckets = defaultdict(list)
            ungrouped = []
            for uid in unit_ids:
                u = self.nodes[uid]
                if u.get("group_source") == "explicit":
                    explicit_buckets[u["group"]].append(uid)
                else:
                    ungrouped.append(uid)
            for grp, uids in sorted(explicit_buckets.items(), key=lambda kv: (-len(kv[1]), kv[0])):
                gid = f"grp:{grp}"
                put({"id": gid, "kind": "group", "dimension": "unit", "label": grp, "code": f"{len(uids)} 单元"})
                add_child(hub_units, gid)
                for uid in uids:
                    add_child(gid, uid)
            if ungrouped:
                ugid = "grp:ungrouped"
                put(
                    {
                        "id": ugid,
                        "kind": "group",
                        "dimension": "unit",
                        "label": "未分组单元",
                        "code": f"{len(ungrouped)} 单元",
                    }
                )
                add_child(hub_units, ugid)
                for uid in ungrouped:
                    add_child(ugid, uid)
        else:
            # Rule 5: No artificial grouping folder when nothing is explicitly grouped
            for uid in unit_ids:
                add_child(hub_units, uid)

        # Under each unit: expand in-place to its tools and models
        for uid in unit_ids:
            for tid in sorted(self.unit_tools.get(uid, ()), key=lambda i: self.nodes[i]["label"].casefold()):
                add_child(uid, tid)
            for mid in sorted(self.unit_models.get(uid, ()), key=lambda i: self.nodes[i]["label"].casefold()):
                add_child(uid, mid)

        # Pillar 2: Application Artifacts & Operators (JAR -> Java Module -> Tool -> Unit)
        hub_art = "hub:artifacts"
        put(
            {
                "id": hub_art,
                "kind": "hub",
                "dimension": "jar",
                "label": "应用制品与调用",
                "code": f"{len(jar_ids)} JAR · {len(tool_ids)} 算子与调用",
            }
        )
        add_child(root_id, hub_art)
        for jid in jar_ids:
            add_child(hub_art, jid)
            mods = self.jar_modules.get(jid, {})
            for mod_name, tids in sorted(mods.items(), key=lambda kv: (-len(kv[1]), kv[0])):
                tids = [t for t in tids if self.nodes[t].get("jar_id", jid) == jid]
                if not tids:
                    continue
                mid_node = f"mod:{jid}:{mod_name}"
                put(
                    {
                        "id": mid_node,
                        "kind": "module",
                        "dimension": "jar",
                        "label": mod_name,
                        "code": f"{len(tids)} 算子与调用",
                        "jar_id": jid,
                    }
                )
                add_child(jid, mid_node)
                for tid in sorted(tids, key=lambda i: self.nodes[i]["label"].casefold()):
                    add_child(mid_node, tid)
                    for uid in sorted(self.tool_units.get(tid, ()), key=lambda i: self.nodes[i]["label"].casefold()):
                        add_child(tid, uid)

        contract_tools = sorted(
            [tid for tid in tool_ids if not self.tool_jars.get(tid)],
            key=lambda i: self.nodes[i]["label"].casefold(),
        )
        if contract_tools:
            cid = "mod:contract-tools"
            put(
                {
                    "id": cid,
                    "kind": "module",
                    "dimension": "tool",
                    "label": "本地契约工具",
                    "code": f"{len(contract_tools)} 项",
                }
            )
            add_child(hub_art, cid)
            for tid in contract_tools:
                add_child(cid, tid)
                for uid in self.tool_units.get(tid, ()):
                    add_child(tid, uid)

        # Pillar 3: Data Models (Namespace -> Model -> Units)
        hub_models = "hub:models"
        put(
            {
                "id": hub_models,
                "kind": "hub",
                "dimension": "model",
                "label": "数据模型域",
                "code": f"{len(model_ids)} 模型",
            }
        )
        add_child(root_id, hub_models)
        for ns, mids in sorted(self.model_namespaces.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            ns_id = f"ns:{ns}"
            put(
                {
                    "id": ns_id,
                    "kind": "namespace",
                    "dimension": "model",
                    "label": ns,
                    "code": f"{len(mids)} 模型",
                }
            )
            add_child(hub_models, ns_id)
            for mid in sorted(mids, key=lambda i: self.nodes[i]["label"].casefold()):
                add_child(ns_id, mid)
                for uid in sorted(self.model_units.get(mid, ()), key=lambda i: self.nodes[i]["label"].casefold()):
                    add_child(mid, uid)

        # Cross-dimension Jump index for CAPSTONE Jump Wing
        seen_jump = set()

        def add_jump(src, dst, rel, role=""):
            if src == dst or (src, dst, rel) in seen_jump:
                return
            seen_jump.add((src, dst, rel))
            jumps[src].append({"targetId": dst, "relation": rel, "role": role})

        for e in self.edges:
            a, b, rel = e["source"], e["target"], e["relation"]
            role = (e.get("mapping") or {}).get("role", "") if rel == "mapping" else ("candidate" if rel == "candidate" else "")
            add_jump(a, b, rel, role)
            add_jump(b, a, rel, role)

        return {
            "root": root_id,
            "nodes": cat_nodes,
            "children": children,
            "jumps": dict(jumps),
        }

    def _value_view(self, center, hops):
        """Show directed same-kind dependencies once per node, retaining shared edges."""
        relation = DEPENDENCIES[self.nodes[center]["kind"]]
        left = [i for i in self.dependents[center] if i != center]
        right = [i for i in self.prerequisites[center] if i != center and i not in left]
        shown = [center, *left, *right]
        used = set(shown)

        def second(near, neighbors):
            groups = defaultdict(list)
            if hops == 2:
                for parent in near:
                    for node in neighbors[parent]:
                        if node not in used:
                            groups[parent].append(node)
                            used.add(node)
                            shown.append(node)
            return dict(groups)

        left2 = second(left, self.dependents)
        right2 = second(right, self.prerequisites)
        edges = [dict(e, dependent=dependency_ends(e)[0]) for e in self.edges if e["relation"] == relation
                 and e["source"] in used and e["target"] in used]
        return dict(up=left, down=right, up2=left2, down2=right2), shown, edges

    def _ego_view(self, center, *, hops=1, role="", column="", module="", unit_view="auto"):
        """CAPSTONE Ego perspective: fixed center with 1-hop / 2-hop upstream & downstream."""
        if not center or center not in self.nodes:
            return {
                "mode": "ego",
                "hops": hops,
                "left": page_of([], 0, WING),
                "right": page_of([], 0, WING),
                "left_total": 0,
                "right_total": 0,
                "left_hint": "",
                "right_hint": "",
                "left2": {},
                "right2": {},
                "nodes": [],
                "edges": [],
            }

        cn = self.nodes[center]
        ckind = cn["kind"]
        left_ids, right_ids = [], []
        value_groups, value_nodes, value_edges = {}, [], []
        left_hint, right_hint = "", ""

        def model_matches(uid, mid):
            for e in self.incident[uid]:
                if e["source"] == uid and e["target"] == mid and e["relation"] in ("mapping", "candidate"):
                    m = e.get("mapping")
                    if role and (not m or m["role"] != role):
                        continue
                    if column and not column_matches(e, column):
                        continue
                    return True
            return False

        if ckind == "jar":
            value_groups, value_nodes, value_edges = self._value_view(center, hops)
            if not value_edges:
                left_hint = "暂无跨包调用证据"
            right_ids = sorted(
                [
                    t
                    for t in self.jar_tools.get(center, ())
                    if not module or t in self.jar_modules[center].get(module, ())
                ],
                key=lambda i: self.nodes[i]["label"].casefold(),
            )
        elif ckind == "tool":
            value_groups, value_nodes, value_edges = self._value_view(center, hops)
            left_ids = list(self.tool_jars.get(center, ()))
            if not left_ids:
                left_hint = "本地契约（无静态 JAR 来源）"
            right_ids = list(self.tool_units.get(center, ()))
        elif ckind == "unit":
            has_values = bool(self.dependents[center] or self.prerequisites[center])
            if unit_view == "auto":
                unit_view = "combined" if has_values and not (role or column) else "resources"
            if unit_view in ("combined", "values"):
                value_groups, value_nodes, value_edges = self._value_view(center, hops)
            left_ids = list(self.unit_tools.get(center, ()))
            if not left_ids:
                left_hint = (
                    "手工编写单元（无上游制品或调用）"
                    if cn.get("origin") == "authored"
                    else "暂未关联上游调用或契约"
                )
            right_ids = [
                m for m in self.unit_models.get(center, ()) if (not (role or column) or model_matches(center, m))
            ]
            if not right_ids:
                right_hint = "暂未映射输出/输入数据模型"
            if unit_view in ("values", "center"):
                left_ids, right_ids = [], []
                left_hint = right_hint = ""
        elif ckind == "model":
            if cn.get("catalog_ref"):
                left_ids = [u for u in self.model_units[center] if model_matches(u, center)]
            elif role == "input":
                left_ids = []
            else:
                left_ids = [
                    u for u in self.model_writers.get(center, ()) if (not column or model_matches(u, center))
                ]
            if role == "output":
                right_ids = []
            else:
                right_ids = [
                    u for u in self.model_readers.get(center, ()) if (not column or model_matches(u, center))
                ]
            if not left_ids:
                left_hint = "暂无写入/候选产生此模型的业务单元"
            if not right_ids:
                right_hint = "暂无消费/读取此模型的业务单元"

        left_part = page_of(left_ids, 0, max(WING, len(left_ids)) if ckind == "tool" else WING)
        right_part = page_of(right_ids, 0, LINEAGE_COL_SIZE if ckind == "jar" else WING)
        shown = [center]
        used = {center, *value_nodes}
        for nid in left_part["items"] + right_part["items"]:
            if nid not in used:
                used.add(nid)
                shown.append(nid)

        left2, right2 = {}, {}
        if hops == 2:
            for lid in left_part["items"]:
                lk = self.nodes[lid]["kind"]
                cands = []
                if lk == "tool":
                    cands = self.tool_jars.get(lid, ())
                elif lk == "unit":
                    cands = self.unit_tools[lid]
                elif lk == "model":
                    cands = self.model_writers.get(lid, ())
                picks = []
                for nid in cands:
                    if nid not in used and (lk == "tool" or len(picks) < 3):
                        used.add(nid)
                        picks.append(nid)
                        shown.append(nid)
                if picks:
                    left2[lid] = picks

            for rid in right_part["items"]:
                rk = self.nodes[rid]["kind"]
                cands = []
                if rk == "tool":
                    cands = self.tool_units.get(rid, ())
                elif rk == "unit":
                    cands = self.unit_models[rid]
                elif rk == "model" and not value_groups:
                    # Shared-model peers belong to the resource drilldown.
                    # They do not establish a dependency on the central unit.
                    cands = [u for u in self.model_units.get(rid, ()) if u != center]
                picks = []
                for nid in cands:
                    if nid not in used and len(picks) < 3:
                        used.add(nid)
                        picks.append(nid)
                        shown.append(nid)
                if picks:
                    right2[rid] = picks

        shown_set = set(shown)
        # An ego view follows the selected paths. Peers may share the same readers
        # and models, which would otherwise add unrelated crossings between wings.
        pairs = {(src, center) for src in left_part["items"]}
        pairs.update((center, dst) for dst in right_part["items"])
        for near, group in left2.items():
            pairs.update((far, near) for far in group)
        for near, group in right2.items():
            pairs.update((near, far) for far in group)
        vis_edges = [
            e for e in self.edges if e["relation"] not in DEPENDENCIES.values()
            and e["source"] in shown_set and e["target"] in shown_set
            and (not cn.get("derived") or (e["source"], e["target"]) in pairs
                 or e["relation"] == "static")
        ]
        shown.extend(n for n in value_nodes if n != center)
        vis_edges.extend(value_edges)
        return {
            "mode": "ego",
            "hops": hops,
            "unit_view": unit_view if ckind == "unit" else "resources",
            "value_groups": value_groups,
            "left": left_part,
            "right": right_part,
            "left_total": len(left_ids),
            "right_total": len(right_ids),
            "left_hint": left_hint,
            "right_hint": right_hint,
            "left2": left2,
            "right2": right2,
            "nodes": [summary(self.nodes[i]) for i in shown],
            "edges": vis_edges,
        }

    def _group_units_list(self, unit_ids, limit_groups=8, limit_items=6):
        return self._group_units(unit_ids, limit_groups, limit_items)

    def _unit_cluster_key(self, uid, group_by):
        u = self.nodes[uid]
        if group_by == "jar":
            jars = self.unit_jars.get(uid)
            if jars:
                j = self.nodes[jars[0]]
                return f"jar:{jars[0]}", f"JAR · {j['label']}"
            return "jar:none", "手工编写 / 契约（无 JAR）"
        if group_by == "model":
            mids = self.unit_models.get(uid)
            if mids:
                ns = self.nodes[mids[0]].get("namespace") or "默认模型域"
                return f"ns:{ns}", ns
            return "ns:none", "未映射模型"
        grp = u.get("group") or "默认分组"
        return f"grp:{grp}", grp

    def _cluster_graph(self, group_by):
        cnodes, cedges = [], {}

        def add_edge(src, dst, relation, role=None):
            key = (src, dst, relation)
            if key not in cedges:
                cedges[key] = {
                    "source": src,
                    "target": dst,
                    "relation": relation,
                    "count": 0,
                    "roles": set(),
                }
            cedges[key]["count"] += 1
            if role:
                cedges[key]["roles"].add(role)

        jar_ids = sorted(
            [nid for nid, n in self.nodes.items() if n["kind"] == "jar"],
            key=lambda jid: (-len(self.jar_units.get(jid, ())), self.nodes[jid]["label"]),
        )
        jar_key_map = {}
        for jid in jar_ids[:8]:
            j = self.nodes[jid]
            cid = f"cluster:jar:{jid}"
            jar_key_map[jid] = cid
            mods = self.jar_modules.get(jid, {})
            tcount = sum(len(v) for v in mods.values())
            cnodes.append(
                {
                    "id": cid,
                    "kind": "jar",
                    "label": j["label"],
                    "code": j["code"],
                    "count": tcount,
                    "module_count": len(mods),
                    "unit_count": len(self.jar_units.get(jid, ())),
                    "modules": sorted(mods)[:4],
                    "sample_id": jid,
                }
            )
        if len(jar_ids) > 8:
            overflow_cid = "cluster:jar:other"
            for jid in jar_ids[8:]:
                jar_key_map[jid] = overflow_cid
            cnodes.append(
                {
                    "id": overflow_cid,
                    "kind": "jar",
                    "label": f"其余 {len(jar_ids) - 8} 个制品",
                    "code": "overflow",
                    "count": sum(self.nodes[j].get("tool_count", 0) for j in jar_ids[8:]),
                    "module_count": 0,
                    "unit_count": len({u for j in jar_ids[8:] for u in self.jar_units.get(j, ())}),
                    "modules": [],
                    "sample_id": jar_ids[8],
                }
            )

        providers = sorted(self.tool_providers.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        tool_key_map = {}
        for prov, tids in providers[:8]:
            cid = f"cluster:tool:{prov}"
            for tid in tids:
                tool_key_map[tid] = cid
            units_used = {u for tid in tids for u in self.tool_units.get(tid, ())}
            cnodes.append(
                {
                    "id": cid,
                    "kind": "tool",
                    "label": prov,
                    "code": f"{len(tids)} 算子与调用",
                    "count": len(tids),
                    "unit_count": len(units_used),
                    "sample_id": tids[0],
                }
            )
        if len(providers) > 8:
            other_cid = "cluster:tool:other"
            rest = [tid for _, tids in providers[8:] for tid in tids]
            for tid in rest:
                tool_key_map[tid] = other_cid
            cnodes.append(
                {
                    "id": other_cid,
                    "kind": "tool",
                    "label": f"其余 {len(providers) - 8} 个提供方",
                    "code": f"{len(rest)} 算子与调用",
                    "count": len(rest),
                    "unit_count": len({u for tid in rest for u in self.tool_units.get(tid, ())}),
                    "sample_id": rest[0],
                }
            )

        raw_uclusters = defaultdict(list)
        label_map = {}
        for nid, n in self.nodes.items():
            if n["kind"] == "unit":
                uk, ul = self._unit_cluster_key(nid, group_by)
                raw_uclusters[uk].append(nid)
                label_map[uk] = ul
        uclusters = sorted(raw_uclusters.items(), key=lambda kv: (-len(kv[1]), label_map[kv[0]]))
        unit_key_map = {}
        for idx, (uk, uids) in enumerate(uclusters):
            if idx < 8:
                cid = f"cluster:unit:{uk}"
                for uid in uids:
                    unit_key_map[uid] = cid
                unresolved = sum(len(self.nodes[u].get("unknowns") or []) for u in uids)
                cnodes.append(
                    {
                        "id": cid,
                        "kind": "unit",
                        "label": label_map[uk],
                        "code": f"{len(uids)} 单元",
                        "count": len(uids),
                        "unresolved_count": unresolved,
                        "sample_id": uids[0],
                        "items": [summary(self.nodes[i]) for i in uids[:5]],
                    }
                )
            else:
                other_cid = "cluster:unit:other"
                for uid in uids:
                    unit_key_map[uid] = other_cid
        if len(uclusters) > 8:
            rest_uids = [u for _, uids in uclusters[8:] for u in uids]
            cnodes.append(
                {
                    "id": other_cid,
                    "kind": "unit",
                    "label": f"其余 {len(uclusters) - 8} 个分组",
                    "code": f"{len(rest_uids)} 单元",
                    "count": len(rest_uids),
                    "unresolved_count": 0,
                    "sample_id": rest_uids[0],
                    "items": [summary(self.nodes[i]) for i in rest_uids[:5]],
                }
            )

        mnamespaces = sorted(self.model_namespaces.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        model_key_map = {}
        for idx, (ns, mids) in enumerate(mnamespaces):
            if idx < 8:
                cid = f"cluster:model:{ns}"
                for mid in mids:
                    model_key_map[mid] = cid
                cand_count = sum(1 for mid in mids if self.nodes[mid].get("candidate"))
                cnodes.append(
                    {
                        "id": cid,
                        "kind": "model",
                        "label": ns,
                        "code": f"{len(mids)} 模型",
                        "count": len(mids),
                        "candidate_count": cand_count,
                        "sample_id": mids[0],
                    }
                )
            else:
                other_cid = "cluster:model:other"
                for mid in mids:
                    model_key_map[mid] = other_cid
        if len(mnamespaces) > 8:
            rest_mids = [m for _, mids in mnamespaces[8:] for m in mids]
            cnodes.append(
                {
                    "id": other_cid,
                    "kind": "model",
                    "label": f"其余 {len(mnamespaces) - 8} 个模型域",
                    "code": f"{len(rest_mids)} 模型",
                    "count": len(rest_mids),
                    "candidate_count": sum(1 for mid in rest_mids if self.nodes[mid].get("candidate")),
                    "sample_id": rest_mids[0],
                }
            )

        for e in self.edges:
            a, b, rel = e["source"], e["target"], e["relation"]
            if rel == "static" and a in jar_key_map and b in tool_key_map:
                add_edge(jar_key_map[a], tool_key_map[b], "static")
            elif rel in ("describe", "propose") and a in tool_key_map and b in unit_key_map:
                add_edge(tool_key_map[a], unit_key_map[b], rel)
            elif rel in ("mapping", "candidate") and a in unit_key_map and b in model_key_map:
                role = "candidate" if rel == "candidate" else (e.get("mapping") or {}).get("role")
                add_edge(unit_key_map[a], model_key_map[b], rel, role=role)

        edge_list = [{**v, "roles": sorted(v["roles"])} for v in cedges.values()]
        return {"group_by": group_by, "nodes": cnodes, "edges": edge_list}

    def _hub_for(self, center_id, *, role="", column="", module=""):
        n = self.nodes[center_id]
        kind = n["kind"]
        if kind == "unit":
            tools, seen_tools = [], set()
            in_models, out_models = {}, {}
            candidates = []
            inputs, users = [], []
            for e in self.incident[center_id]:
                rel = e["relation"]
                if rel == "returns_to":
                    incoming = e["target"] == center_id
                    target = self.nodes[e["source"] if incoming else e["target"]]
                    (inputs if incoming else users).append(dict(
                        summary(target), candidate_id=target["derived"]["candidate"], site=e["site"], offset=e["offset"]
                    ))
                elif rel in ("describe", "propose") and e["target"] == center_id:
                    tid = e["source"]
                    if tid not in seen_tools:
                        seen_tools.add(tid)
                        ts = summary(self.nodes[tid])
                        jars = self.tool_jars.get(tid, [])
                        ts["jar"] = summary(self.nodes[jars[0]]) if jars else None
                        tools.append(ts)
                elif rel == "mapping" and e["source"] == center_id:
                    mid = e["target"]
                    m = e["mapping"]
                    bucket = in_models if m["role"] == "input" else out_models
                    if mid not in bucket:
                        bucket[mid] = {**summary(self.nodes[mid]), "columns": [], "role": m["role"]}
                    if m["column"] not in bucket[mid]["columns"]:
                        bucket[mid]["columns"].append(m["column"])
                elif e.get("catalog_basis") and e["source"] == center_id:
                    candidates.append(dict(summary(self.nodes[e["target"]]), basis=e["catalog_basis"], sites=e["sites"], attributes=e.get("attributes",[]), metrics=e.get("metrics",[]), catalog_fields=e["catalog_fields"]))
                elif rel == "candidate" and e["source"] == center_id:
                    mid = e["target"]
                    if mid not in out_models:
                        out_models[mid] = {
                            **summary(self.nodes[mid]),
                            "columns": [],
                            "role": "candidate",
                            "caution": e.get("caution", ""),
                        }
            grp = n.get("group") or "默认分组"
            peers = [uid for uid in self.unit_groups.get(grp, []) if uid != center_id] if n.get("group_source") == "explicit" else []
            return {
                "kind": "unit",
                "group": grp,
                "group_source": n.get("group_source", "default"),
                "origin": n.get("origin", "distilled"),
                "tools": tools[:12],
                "total_tools": len(tools),
                "catalog_models": candidates[:12],
                "value_inputs": inputs[:12],
                "value_users": users[:12],
                "total_value_inputs": len(inputs),
                "total_value_users": len(users),
                "derived": n.get("derived"),
                "review_sheet": review_sheet(n, candidates, inputs, users),
                "input_models": list(in_models.values())[:12],
                "output_models": list(out_models.values())[:12],
                "peers": {
                    "group": grp,
                    "total": len(peers),
                    "items": [summary(self.nodes[i]) for i in peers[:6]],
                },
            }
        if kind == "jar":
            mods = self.jar_modules.get(center_id, {})
            mod_rows = []
            for mod_name, tids in sorted(mods.items(), key=lambda kv: (-len(kv[1]), kv[0])):
                mod_units = {u for tid in tids for u in self.tool_units.get(tid, ())}
                mod_rows.append(
                    {
                        "module": mod_name,
                        "tool_count": len(tids),
                        "unit_count": len(mod_units),
                        "sample_tool_id": tids[0],
                        "tools": [summary(self.nodes[t]) for t in tids[:6]],
                    }
                )
            return {
                "kind": "jar",
                "calls": [dict(e, peer=self.nodes[e["target"] if e["source"] == center_id else e["source"]]["label"])
                          for e in self.incident[center_id] if e["relation"] == "jar_calls"],
                "path": n.get("path", ""),
                "path_source": n.get("path_source", "inferred"),
                "total_modules": len(mod_rows),
                "total_tools": sum(len(v) for v in mods.values()),
                "distilled_units": len(self.jar_units.get(center_id, ())),
                "active_module": module,
                "modules": mod_rows[:20],
            }
        if kind == "model":
            writer_ids = self.model_writers.get(center_id, [])
            reader_ids = self.model_readers.get(center_id, [])
            if role or column:
                w_out, r_out = [], []
                for e in self.incident[center_id]:
                    m = e.get("mapping")
                    if role and (not m or role != m["role"]):
                        continue
                    if column and not column_matches(e, column):
                        continue
                    uid = e["source"]
                    if e.get("catalog_basis"):
                        continue
                    if (e["relation"] == "candidate" or (m and m["role"] == "output")) and uid not in w_out:
                        w_out.append(uid)
                    elif m and m["role"] == "input" and uid not in r_out:
                        r_out.append(uid)
                writer_ids, reader_ids = w_out, r_out
            return {
                "kind": "model",
                "namespace": n.get("namespace") or "默认模型域",
                "catalog_units": [dict(summary(self.nodes[e["source"]]), basis=e["catalog_basis"], sites=e["sites"], attributes=e.get("attributes",[]), metrics=e.get("metrics",[]))
                                  for e in self.incident[center_id] if e.get("catalog_basis") and not role
                                  and (not column or column_matches(e,column))][:12],
                "writers": {"total": len(writer_ids), "groups": self._group_units(writer_ids)},
                "readers": {"total": len(reader_ids), "groups": self._group_units(reader_ids)},
            }
        # kind == "tool"
        jars = [dict(summary(self.nodes[e["source"]]), roles=e.get("roles", {}))
                for e in self.incident[center_id] if e["relation"] == "static"]
        uids = self.tool_units.get(center_id, [])
        mids = []
        seen_m = set()
        for uid in uids:
            for mid in self.unit_models.get(uid, ()):
                if mid not in seen_m:
                    seen_m.add(mid)
                    mids.append(mid)
                    if len(mids) >= 8:
                        break
            if len(mids) >= 8:
                break
        return {
            "kind": "tool",
            "module": n.get("module") or "",
            "jars": jars,
            "boundary": n.get("boundary"),
            "context": [dict(summary(self.nodes[c["jar"]]), roles=c["roles"])
                        for e in self.incident[center_id] for c in e.get("context", ())
                        if c["jar"] in self.nodes],
            "total_units": len(uids),
            "unit_groups": self._group_units(uids),
            "models": [summary(self.nodes[i]) for i in mids],
        }

    def _outline(self, group_by):
        if group_by == "jar":
            groups = []
            jar_ids = sorted(
                [nid for nid, n in self.nodes.items() if n["kind"] == "jar"],
                key=lambda jid: (-len(self.jar_units.get(jid, ())), self.nodes[jid]["label"]),
            )
            for jid in jar_ids[:24]:
                j = self.nodes[jid]
                mods = self.jar_modules.get(jid, {})
                groups.append(
                    {
                        "key": jid,
                        "kind": "jar",
                        "label": j["label"],
                        "code": j["code"],
                        "count": sum(len(v) for v in mods.values()),
                        "unit_count": len(self.jar_units.get(jid, ())),
                        "sample_id": jid,
                        "modules": [
                            {
                                "module": mod,
                                "count": len(tids),
                                "items": [summary(self.nodes[t]) for t in tids[:6]],
                            }
                            for mod, tids in sorted(mods.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:8]
                        ],
                    }
                )
            unlinked = [
                nid for nid, n in self.nodes.items() if n["kind"] == "tool" and not self.tool_jars.get(nid)
            ]
            if unlinked:
                groups.append(
                    {
                        "key": "unlinked",
                        "kind": "tool",
                        "label": "本地契约（无静态 JAR）",
                        "code": "",
                        "count": len(unlinked),
                        "unit_count": len({u for t in unlinked for u in self.tool_units.get(t, ())}),
                        "sample_id": unlinked[0],
                        "modules": [
                            {
                                "module": "无制品来源",
                                "count": len(unlinked),
                                "items": [summary(self.nodes[t]) for t in unlinked[:6]],
                            }
                        ],
                    }
                )
            return {"group_by": "jar", "groups": groups}
        if group_by == "model":
            rows = sorted(self.model_namespaces.items(), key=lambda kv: (-len(kv[1]), kv[0]))
            return {
                "group_by": "model",
                "groups": [
                    {
                        "key": ns,
                        "kind": "model",
                        "label": ns,
                        "count": len(mids),
                        "sample_id": mids[0],
                        "items": [summary(self.nodes[m]) for m in mids[:8]],
                    }
                    for ns, mids in rows[:24]
                ],
            }
        # domain (default)
        rows = sorted(
            self.unit_groups.items(),
            key=lambda kv: (0 if kv[0] != "默认分组" else 1, -len(kv[1]), kv[0]),
        )
        return {
            "group_by": "domain",
            "groups": [
                {
                    "key": grp,
                    "kind": "unit",
                    "label": grp,
                    "count": len(uids),
                    "sample_id": uids[0],
                    "items": [summary(self.nodes[u]) for u in uids[:8]],
                }
                for grp, uids in rows[:30]
            ],
        }

    def view(
        self,
        *,
        kind="",
        query="",
        focus="",
        mode="auto",
        role="",
        column="",
        group_by="domain",
        module="",
        group="",
        namespace="",
        origin="",
        only_linked=False,
        hops=1,
        unit_view="auto",
        left=0,
        right=0,
        jar_page=0,
        tool_page=0,
        unit_page=0,
        model_page=0,
        focus_pages=None,
        results=0,
    ):
        if (
            kind not in ("", *KINDS)
            or mode not in ("auto", "lineage", "catalog", "ego", "overview", "focus", "cluster", "operators")
            or role not in ("", "input", "output")
            or group_by not in ("domain", "jar", "model")
            or origin not in ("", "distilled", "authored", "contract")
            or type(only_linked) is not bool
            or (focus_pages is not None and (
                not isinstance(focus_pages, dict)
                or any(k not in KINDS or type(v) is not int or v < 0 for k, v in focus_pages.items())
            ))
            or unit_view not in ("auto", "combined", "values", "resources", "center")
            or hops not in (1, 2)
            or not all(
                type(i) is int and i >= 0
                for i in (left, right, results, jar_page, tool_page, unit_page, model_page)
            )
            or not all(
                isinstance(s, str) and len(s) <= 512
                for s in (query, focus, column, module, group, namespace)
            )
            or len(module) > 256
            or len(group) > 128
            or len(namespace) > 128
        ):
            raise ValueError("Invalid view")
        overview = {
            k: v for k, v in self.distillation.items() if k not in {"groups", "deferred"}
        }
        if mode == "operators":
            releases = page_of(self.distillation["groups"], results, PAGE)
            releases["items"] = [
                dict(item, origins=page_of(item["origins"], left, PAGE))
                for item in releases["items"]
            ]
            return dict(
                overview, releases=releases,
                deferred=page_of(self.distillation["deferred"], unit_page, PAGE),
            )
        q = query.strip().casefold()
        hits = []
        if q or kind:
            hits = [
                key
                for key, n in self.nodes.items()
                if (not kind or n["kind"] == kind)
                and (not group or (n["kind"] == "unit" and n.get("group") == group))
                and (not origin or (n["kind"] == "unit" and n.get("origin") == origin))
                and q in self.terms[key]
            ]
        matches = page_of(hits, results, PAGE)
        ids = matches["items"]
        if kind or q:
            center = focus if focus in ids else next(iter(ids), None)
        else:
            center = focus if focus in self.nodes else self.default
        matches["items"] = [summary(self.nodes[i]) for i in ids]
        response = {
            "counts": dict(self.counts),
            "distillation": overview,
            "total": len(self.nodes),
            "relations": len(self.edges),
            "matches": matches,
            "small": self.small,
            "has_explicit_groups": self.has_explicit_groups,
            "center": self.nodes.get(center),
            "nodes": [],
            "edges": [],
            "executable": False,
        }
        if not kind:
            response["outline"] = self._outline(group_by)

        if not kind and mode == "catalog":
            response["mode"] = "catalog"
            response["catalog_tree"] = self._catalog_view()
            if center:
                response["hub"] = self._hub_for(center, role=role, column=column, module=module)
            return response

        if not kind and mode == "lineage" and not q:
            lin = self._lineage_view(
                center,
                jar_page=jar_page,
                tool_page=tool_page,
                unit_page=unit_page,
                model_page=model_page,
                focus_pages=focus_pages,
                only_linked=only_linked,
                group=group,
                module=module,
                namespace=namespace,
                origin=origin,
                role=role,
                column=column,
            )
            response.update(lin)
            if center:
                response["hub"] = self._hub_for(center, role=role, column=column, module=module)
            return response

        if not kind and mode == "ego" and not q:
            filter_mod = module if (center and self.nodes[center]["kind"] == "jar") else ""
            ego = self._ego_view(center, hops=hops, role=role, column=column, module=filter_mod, unit_view=unit_view)
            response.update(ego)
            if center:
                response["hub"] = self._hub_for(center, role=role, column=column, module=filter_mod)
            return response

        if not center:
            return response
        by_side = {"left": {}, "right": {}}
        filter_mod = module if self.nodes[center]["kind"] == "jar" else ""
        for e in self.incident[center]:
            m = e.get("mapping")
            if role and (not m or role != m["role"]):
                continue
            if column and not column_matches(e, column):
                continue
            incoming = e["target"] == center
            direction = "left" if incoming else "right"
            neighbor = e["source"] if incoming else e["target"]
            if filter_mod and direction == "right" and self.nodes[neighbor].get("module") != filter_mod:
                continue
            by_side[direction].setdefault(neighbor, []).append(e)
        # Paginate identities, not edges. Keep parallel mappings on the same page.
        shown = [center]
        links = []
        for side, number in (("left", left), ("right", right)):
            groups = by_side[side]
            part = page_of(list(groups), number, WING)
            response[side] = part
            for key in part["items"]:
                shown.append(key)
                links.extend(groups[key])
        if not kind and mode == "cluster" and not (q or role or column):
            response["mode"] = "cluster"
            response["cluster_graph"] = self._cluster_graph(group_by)
        elif not kind and mode != "focus" and self.small and not (q or role or column):
            response["mode"] = "overview"
            shown = list(self.nodes)
            links = self.edges
        else:
            response["mode"] = "focus"
        response["nodes"] = [summary(self.nodes[i]) for i in shown]
        response["edges"] = links
        response["hub"] = self._hub_for(center, role=role, column=column, module=filter_mod)
        if self.nodes[center]["kind"] == "jar":
            response["lineages"] = [
                self.nodes[i]["tool"]["lineage"] for i in response["right"]["items"]
                if self.nodes[i].get("tool", {}).get("lineage")
            ]
        return response


def storage_version(database):
    """Observations can change without updating drafts, including in WAL mode."""
    def stamp(path):
        try:
            info = path.stat()
        except FileNotFoundError:
            return None
        return info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns

    return stamp(database), stamp(database.with_name(database.name + "-wal"))


class GraphReader:
    """Keep one immutable graph per deployment, refreshed from a consistent SQLite snapshot."""

    def __init__(self, store):
        self.store = store
        self.lock = Lock()
        self.version = None
        self.views = {}

    def read(self, params):
        if not isinstance(params, dict):
            raise ValueError("Expected view parameters")
        scope = params.get("scope", "all")
        if scope not in ("all", "fixture", "knowledge", "draft"):
            raise ValueError("Invalid scope")
        with self.lock, closing(self.store.connect()) as db:
            stamp = storage_version(self.store.path)
            db.execute("BEGIN")
            version = tuple(
                (row["id"], row["revision"])
                for row in db.execute(
                    "SELECT id, revision FROM drafts ORDER BY updated DESC, id"
                )
            )
            version = (version, stamp)
            if self.version != version:
                self.graph = stored_graph(db)
                self.views.clear()
                # Re-read next time if a concurrent commit raced our snapshot.
                self.version = version if stamp == storage_version(self.store.path) else None
            if scope not in self.views:
                self.views[scope] = Projection(self.graph, scope)
            projection = self.views[scope]
        return projection.view(**{k: v for k, v in params.items() if k != "scope"})
