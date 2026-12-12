"""Bounded read projections. AKG relations remain a graph, including parallel field edges."""

from collections import Counter, defaultdict
from contextlib import closing
import json
from threading import Lock

from .graph import build_graph

KINDS = ("jar", "tool", "unit", "model")
WING = 6
OVERVIEW = 18
PAGE = 12


def page_of(rows, number, size):
    pages = max(1, (len(rows) + size - 1) // size)
    number = min(number, pages - 1)
    return {
        "total": len(rows),
        "pages": pages,
        "page": number,
        "items": rows[number * size : (number + 1) * size],
    }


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
        )
        if k in n
    }
    if "tool" in n:
        result.update(static=bool(n["tool"]["lineage"]), revision=n["tool"]["revision"])
    if n.get("logic_ir"):
        result["fields"] = len(n["logic_ir"]["mappings"])
    return result


def keywords(node):
    ir = node.get("logic_ir") or {}
    tool = node.get("tool") or {}
    return " ".join(
        [
            node["label"],
            node["code"],
            node.get("question", ""),
            node.get("revision", ""),
            tool.get("revision", ""),
            (tool.get("lineage") or {}).get("anchor", ""),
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
        for e in graph["edges"]:
            if e["relation"] in ("describe", "propose") and e["target"] in allowed:
                allowed.add(e["source"])
            elif e["relation"] in ("candidate", "mapping") and e["source"] in allowed:
                allowed.add(e["target"])
        for e in graph["edges"]:
            if e["relation"] == "static" and e["target"] in allowed:
                allowed.add(e["source"])
        self.nodes = {n["id"]: n for n in graph["nodes"] if n["id"] in allowed}
        self.edges = []
        self.incident = defaultdict(list)
        self.terms = {key: [keywords(n)] for key, n in self.nodes.items()}
        for e in graph["edges"]:
            a, b = e["source"], e["target"]
            if a not in allowed or b not in allowed:
                continue
            self.edges.append(e)
            for key in (a, b):
                self.incident[key].append(e)
                if "mapping" in e:
                    m = e["mapping"]
                    self.terms[key].append(
                        (m["model"] + "." + m["column"] + " " + m["field"]).casefold()
                    )
        self.terms = {k: " ".join(v) for k, v in self.terms.items()}
        self.counts = Counter(n["kind"] for n in self.nodes.values())
        self.small = (
            len(allowed) <= OVERVIEW and max(self.counts.values(), default=0) <= WING
        )
        self.default = next(
            (
                n["id"]
                for n in self.nodes.values()
                if n["kind"] == "unit" and (self.small or n["scope"] == "draft")
            ),
            next(iter(self.nodes), None),
        )

    def view(
        self,
        *,
        kind="",
        query="",
        focus="",
        mode="auto",
        role="",
        column="",
        left=0,
        right=0,
        results=0,
    ):
        if (
            kind not in ("", *KINDS)
            or mode not in ("auto", "overview", "focus")
            or role not in ("", "input", "output")
            or not all(type(i) is int and i >= 0 for i in (left, right, results))
            or not all(
                isinstance(s, str) and len(s) <= 512 for s in (query, focus, column)
            )
        ):
            raise ValueError("Invalid view")
        q = query.strip().casefold()
        hits = []
        if q or kind:
            hits = [
                key
                for key, n in self.nodes.items()
                if (not kind or n["kind"] == kind) and q in self.terms[key]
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
            "total": len(self.nodes),
            "relations": len(self.edges),
            "matches": matches,
            "small": self.small,
            "center": self.nodes.get(center),
            "nodes": [],
            "edges": [],
            "executable": False,
        }
        if not center:
            return response
        by_side = {"left": {}, "right": {}}
        for e in self.incident[center]:
            m = e.get("mapping")
            if role and (not m or role != m["role"]):
                continue
            if column and (not m or m["column"] != column):
                continue
            incoming = e["target"] == center
            direction = "left" if incoming else "right"
            neighbor = e["source"] if incoming else e["target"]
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
        if not kind and mode != "focus" and self.small and not (q or role or column):
            response["mode"] = "overview"
            shown = list(self.nodes)
            links = self.edges
        else:
            response["mode"] = "focus"
        response["nodes"] = [summary(self.nodes[i]) for i in shown]
        response["edges"] = links
        if self.nodes[center]["kind"] == "jar":
            response["lineages"] = [
                self.nodes[i]["tool"]["lineage"] for i in response["right"]["items"]
            ]
        return response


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
            db.execute("BEGIN")
            version = tuple(
                (row["id"], row["revision"])
                for row in db.execute(
                    "SELECT id, revision FROM drafts ORDER BY updated DESC, id"
                )
            )
            if self.version != version:
                self.graph = build_graph(
                    (row["id"], json.loads(row["document"]))
                    for row in db.execute(
                        "SELECT id, document FROM drafts ORDER BY updated DESC, id"
                    )
                )
                self.views.clear()
                self.version = version
            if scope not in self.views:
                self.views[scope] = Projection(self.graph, scope)
            projection = self.views[scope]
        return projection.view(**{k: v for k, v in params.items() if k != "scope"})
