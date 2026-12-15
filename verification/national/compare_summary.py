"""Read-only summary of isolated, already replayed experiments. No answers are supplied to inference."""

from collections import Counter
from contextlib import closing
from pathlib import Path
import sqlite3
from akg.knowledge import digest
from workbench.graph import stored_graph
from verification.probes.guard import check
from .site_compare import profile
from .site_review import read

STAGES = ("static", "supplement", "pairs", "boundaries", "adjudication")


def review_stats(path, port, *, expected_graph=None):
    model = profile(port)
    logs = {}
    audits = {}
    for stage in STAGES:
        t = read(path / (stage + ".timing.json"))
        a = read(path / (stage + ".json"))
        check(
            t["accepted"]
            and t["stage"] == stage
            and a["model"] == model["model"] == t["model"]
            and a["profile"] == model["profile_revision"]
            and t["attempt"] == a["attempt"]
            and digest(a["response"]) == a["response_sha"],
            "audit mismatch",
        )
        logs[stage] = t
        audits[stage] = a

    def items(k):
        return audits[k]["response"]["items"]

    with closing(
        sqlite3.connect((path / "stage/drafts.sqlite3").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.row_factory = sqlite3.Row
        check(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "integrity")
        graph = stored_graph(db)
    from workbench.explore import Projection

    if expected_graph is not None:
        check(digest(graph) == expected_graph, "comparison graph drift")
    view = Projection(graph, "draft")
    units = [x["derived"] for x in view.nodes.values() if x["kind"] == "unit"]
    check(
        len(units) == 10
        and all(
            u["discovery_model"] == model["model"]
            and u["discovery_review"]["audit"] == digest(audits)
            and not u["executable"]
            for u in units
        ),
        "draft provenance",
    )
    print(
        path.parent.name,
        "seconds",
        [t["seconds"] for t in logs.values()],
        round(sum(t["seconds"] for t in logs.values()), 3),
        "retries",
        sum(t["attempt"] for t in logs.values()),
        "audit",
        digest(audits)[:12],
        "graph",
        digest(graph)[:12],
    )
    print(
        "roles",
        Counter(x["role"] for x in items("supplement")),
        "field",
        Counter(x["axes"][1] for x in items("supplement")),
        "pairs",
        Counter(x["decision"] for x in items("pairs")),
    )
    print(
        "selected",
        sorted(
            x["id"] for x in items("adjudication") if x["kind"] in {"rule", "composite"}
        ),
    )
    return logs


def main(root):
    logs = [review_stats(root / port / "review", port) for port in ("8015", "8016")]
    print(
        "same payload",
        [
            stage
            for stage in STAGES
            if logs[0][stage]["input"] == logs[1][stage]["input"]
        ],
    )
    for mode in ("objects", "classic", "split", "extended"):
        requests = set()
        for port in ("8015", "8016"):
            name = "bus_objects" if mode == "objects" else "bus_metrics"
            a = read(root / (port + "-" + mode) / (name + ".json"))
            check(
                a["model"] == profile(port)["model"]
                and a["profile"] == profile(port)["profile_revision"]
                and digest(a["response"]) == a["response_sha"],
                "wrong discovery model",
            )
            requests.add(a["request"])
            if mode != "objects":
                rows = a["response"]["items"]
                print(
                    mode,
                    port,
                    "object",
                    sum(x["decision"] == "object" for x in rows),
                    "with picks",
                    [x["id"] for x in rows if x["picks"]],
                )
        check(len(requests) == 1, "different discovery requests")


if __name__ == "__main__":
    main(Path("/results"))
