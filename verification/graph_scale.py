"""Synthetic fan-out experiment. No deployed workspace or gateway access."""

import json
from time import perf_counter

from workbench.graph import build_graph, sample_document
from workbench.explore import Projection


def examples(size):
    base = sample_document()
    for i in range(size):
        key = f"DEMO-{i + 1:05}"
        model = "fixture.Shared"
        mappings = [
            dict(
                model=model,
                column="status",
                field="state",
                role="input" if i % 2 == 0 else "output",
            ),
            dict(model=model, column="code", field="code", role="input"),
        ]
        yield (
            key,
            {
                "knowledge": {
                    **base["knowledge"],
                    "unit": key,
                    "title": "合成单元 " + key,
                },
                "logic_ir": {**base["logic_ir"], "mappings": mappings},
            },
        )


def measure(size):
    start = perf_counter()
    graph = build_graph(examples(size))
    index = Projection(graph)
    elapsed = perf_counter() - start
    model = next(n for n in graph["nodes"] if n["label"] == "fixture.Shared")
    view = index.view(focus=model["id"])
    filtered = index.view(focus=model["id"], column="status", role="input")
    assert filtered["left"]["total"] == (size + 1) // 2

    def byte_count(obj):
        return len(json.dumps(obj, ensure_ascii=True).encode())

    return (
        size,
        len(graph["nodes"]),
        len(graph["edges"]),
        len(view["nodes"]),
        len(view["edges"]),
        filtered["left"]["total"],
        byte_count(graph),
        byte_count(view),
        round(elapsed * 1000),
    )


if __name__ == "__main__":
    print(
        "drafts nodes edges visible links status_inputs full_bytes view_bytes cold_ms"
    )
    for size in (10, 100, 1000, 10000):
        print(*measure(size))
