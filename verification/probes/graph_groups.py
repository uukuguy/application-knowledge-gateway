"""Read-only experiment on draft group identities. No draft or catalog is edited."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from akg.knowledge import digest
from workbench.graph import stored_graph
from .guard import check


def keys(db):
    result = {}
    for key, raw, ref, report in db.execute(
        """SELECT d.id,d.document,i.revision,e.report FROM drafts d
        JOIN discovery_imports i ON i.draft=d.id
        JOIN discovery_evidence e ON e.revision=i.revision"""
    ):
        doc = json.loads(raw)
        data = json.loads(report)
        check(ref == digest(data), "broken report reference")
        entries = {u["entry"] for u in data["units"]}
        matches = [
            e["item"]
            for e in doc["knowledge"]["evidence"]
            if e["ref"] == ref
            and e["item"] in entries
            and digest([e["project"], e["item"], ref])[:32] == key
        ]
        if len(matches) == 1:
            result[key] = digest(["entry", data["artifacts"], matches[0]])
    return result


def group(node, entries):
    if node["kind"] == "unit" and node["scope"] == "draft":
        return entries.get(node["draft"], node["id"])
    if node["kind"] == "tool" and not node["contract"] and node["module"] != "fixture":
        lineage = node["tool"].get("lineage") or {}
        if lineage.get("jar_sha256") and lineage.get("anchor"):
            return digest(["anchor", lineage["jar_sha256"], lineage["anchor"]])
    return node["id"]


def assess(graph, entries):
    buckets = defaultdict(list)
    index = {}
    for n in graph["nodes"]:
        key = group(n, entries)
        index[n["id"]] = (key, len(buckets[key]))
        buckets[key].append(n)
    edges = defaultdict(list)
    for edge in graph["edges"]:
        details = dict(edge)
        a, i = index[details.pop("source")]
        b, j = index[details.pop("target")]
        edges[a, b, details.pop("relation")].append((i, j, details))
    # Restore only the pairs recorded in the group, retaining revision-local metadata.
    expanded = [
        dict(
            details,
            source=buckets[a][i]["id"],
            target=buckets[b][j]["id"],
            relation=relation,
        )
        for (a, b, relation), rows in edges.items()
        for i, j, details in rows
    ]
    check(
        Counter(map(digest, expanded)) == Counter(map(digest, graph["edges"])),
        "changed edge",
    )

    def reverse(rows):
        return Counter(
            (e["target"], e["source"], e["report"], field)
            for e in rows
            if e["relation"] == "candidate"
            for field in e.get("catalog_fields", ())
        )

    check(reverse(expanded) == reverse(graph["edges"]), "changed field lookup")
    # Count false endpoint pairs a naive group expansion would introduce.
    phantom = Counter()
    for (a, b, relation), rows in edges.items():
        phantom[relation] += len(buckets[a]) * len(buckets[b]) - len(
            {(i, j) for i, j, _ in rows}
        )

    def kinds(nodes):
        return Counter(n["kind"] for n in nodes)

    return dict(
        nodes=kinds(graph["nodes"]),
        groups=kinds(v[0] for v in buckets.values()),
        draft_sizes=Counter(
            len(v) for v in buckets.values() if v[0].get("scope") == "draft"
        ),
        edges=len(expanded),
        group_edges=len(edges),
        field_links=reverse(expanded).total(),
        naive_extra_pairs=phantom,
        executable=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    path = parser.parse_args().db.resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        result = assess(stored_graph(db), keys(db))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
