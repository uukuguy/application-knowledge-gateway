"""Join a local Gateway metadata projection to GOAS potential sources, offline."""
import json
from pathlib import Path
import sys

lineage = json.loads((Path(__file__).resolve().parents[1] /
                      "ground-truth/data-lineage.json").read_text())
snapshot = json.loads(Path(sys.argv[1]).read_text())
if (snapshot["provider"], snapshot["driver"], snapshot["scope"]) != (
        "grid-default", "sqlite", "physical schema only"):
    raise ValueError("expected local-dev physical schema projection")

models = snapshot["models"]
for unit, sources in lineage.items():
    candidates = []
    for source in sources:
        if source not in models:
            candidates.append(source + " (synthetic only)")
            continue
        model = models[source]
        columns = [c["name"] for c in model["columns"] if c["type"]]
        if not columns:
            raise ValueError("missing schema for " + source)
        candidates.append(source + " ~ " + model["table"] + "(" + ",".join(columns) + ")")
    print(unit, *candidates, sep=" | ")
