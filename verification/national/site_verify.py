"""Verify the complete intranet audit chain offline, including the staged graph."""

from collections import Counter
from contextlib import closing
import json
import sqlite3

from akg.knowledge import digest
from verification.probes.guard import check
from workbench.graph import stored_graph
from workbench.explore import Projection
from .site_review import main as review, OUT, BUILD, read


def main():
    receipt = read(BUILD.parent / "site.json")
    if "bus_evidence" in receipt:
        clues = receipt["bus_evidence"]
        print(
            "read sites",
            len(clues),
            "object hypotheses",
            sum("term" in h for h in clues),
            "with metrics",
            sum(bool(h.get("metrics")) for h in clues),
            "metric candidates",
            sum(len(h.get("metrics", [])) for h in clues),
        )
    if "directory_evidence" in receipt:
        from .site_dir_bind import build_receipt

        check(build_receipt() == receipt, "directory receipt mismatch")
    if "directory_fit" in receipt.get("directory_audits", {}):
        hits = receipt["directory_evidence"]
        bound = [h for h in hits if h["review"] == "candidate"]
        check(
            all(h["route"] and h["table_fit"] == "declared" for h in bound),
            "unsupported model edge",
        )
        print(
            "object hypotheses",
            Counter(h["relevance"] for h in hits),
            "table fit",
            Counter(h["table_fit"] for h in hits),
            "consumers",
            len(
                {i for h in hits if h["relevance"] != "unknown" for i in h["consumers"]}
            ),
            "routed consumers",
            len({i for h in bound for i in h["consumers"]}),
        )
    names = ("static", "supplement", "pairs", "boundaries", "adjudication")
    audits = {k: read(OUT / (k + ".json")) for k in names}
    manifest = read(OUT / "run.json")
    for a in audits.values():
        check(
            a["model"] == manifest["model"] == "deepseek-v41"
            and a["profile"] == manifest["profile"]
            and digest(a["response"]) == a["response_sha"],
            "mixed or altered response",
        )
    path = OUT / "stage/drafts.sqlite3"
    check(path.is_file(), "missing stage")
    review(verify_only=True)
    expected = digest(audits)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        check(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "database")
        rows = db.execute("""SELECT i.note,i.initial,i.revision,d.document,d.revision AS current
                FROM discovery_imports i JOIN drafts d ON d.id=i.draft""").fetchall()
        check(
            len(rows) == len(read(BUILD / "report.json")["units"]) == 10,
            "missing entry",
        )
        for row in rows:
            info = json.loads(row["note"])["inference"]
            check(
                row["initial"] == row["current"] == digest(json.loads(row["document"]))
                and row["revision"] == manifest["application"]
                and info["catalog"] == manifest["catalog"]
                and info["model"] == manifest["model"]
                and info["audit"] == expected,
                "unbound inference",
            )
        graph = stored_graph(db)
    view = Projection(graph, "draft")
    units = [n for n in view.nodes.values() if n["kind"] == "unit"]
    check(len(units) == 10, "graph coverage")
    for n in units:
        proof = n["derived"]
        check(
            proof["discovery_model"] == manifest["model"]
            and proof["discovery_review"]["audit"] == expected
            and not proof["executable"],
            "invalid review",
        )
        for mode in ("lineage", "ego", "focus", "catalog"):
            view.view(mode=mode, focus=n["id"], hops=2)
    if any("object_reviews" in h for h in receipt.get("bus_evidence", [])):
        expected_edges = {}
        for h in receipt["bus_evidence"]:
            if "term" in h:
                for u in h["consumers"]:
                    fields = expected_edges.setdefault((u, h["term"]), set())
                    fields.update("指标 " + m["name"] for m in h["metrics"])
        actual_edges = {}
        for edge in view.edges:
            if edge["relation"] != "candidate":
                continue
            u = view.nodes[edge["source"]]["derived"]["candidate"]
            term = view.nodes[edge["target"]]["code"]
            check(not edge["metrics"], "candidate marked as verified")
            actual_edges[u, term] = set(edge["catalog_fields"])
        check(actual_edges == expected_edges, "mismatched bus metric projection")
        print(
            "candidate edges",
            len(actual_edges),
            "with metric suggestions",
            sum(bool(v) for v in actual_edges.values()),
        )
    print("verified", manifest["model"], "audit", expected, "graph", digest(graph))
    print(
        Counter(n["kind"] for n in view.nodes.values()),
        Counter(e["relation"] for e in view.edges),
    )
    print(Counter(n["derived"]["discovery_review"]["grade"] for n in units))


if __name__ == "__main__":
    main()
