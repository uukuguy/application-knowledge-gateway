"""Map positional query binds to the visible entry. Preserve ambiguity and coverage gaps."""

from collections import defaultdict, deque

from .queries import arguments
from .returns import parameters

MAX_PATHS = 128
MAX_STEPS = 1024
MAX_HOPS = 32


def through(args, mapping):
    if not args:
        return ()
    return tuple(
        mapping[t["value"]]
        if t["op"] == "parameter" and t["value"] < len(mapping)
        else None
        for t in args
    )


def attach(units, calls, expressions, evidence):
    by_location = {(r["method"], r["offset"]): r for r in evidence["observations"]}
    ports = set(evidence["ports"])
    for unit in units:
        outgoing = defaultdict(list)
        for i in unit["site_ids"]:
            outgoing[calls[i]["caller"]].append(i)
        entry = unit["entry"]
        queue = deque([(entry, [], tuple(range(len(parameters(entry)))), {entry})])
        steps = 0
        routes = []
        gaps = set()
        while queue:
            method, path, mapping, seen = queue.popleft()
            root = expressions.get(method, {}).get("root")
            for i in outgoing[method]:
                steps += 1
                if steps > MAX_STEPS or len(routes) >= MAX_PATHS:
                    gaps.add("query_budget")
                    queue.clear()
                    break
                if len(path) >= MAX_HOPS:
                    gaps.add("query_depth")
                    continue
                site = calls[i]
                dst = site["callee"]
                args = arguments(root, site["offset"])
                positions = through(args, mapping)
                if dst in ports:
                    obs = by_location[method, site["offset"]]
                    row = dict(path=path + [i], site=i)
                    if "gap" in obs:
                        row["gap"] = obs["gap"]
                    else:
                        row.update(
                            table=obs["table"],
                            columns=obs["columns"],
                            literal=obs["literal"],
                        )
                        predicates = []
                        for j, predicate in enumerate(obs["predicates"], 1):
                            source = positions[j] if j < len(positions) else None
                            predicates.append(dict(predicate, bind=j, parameter=source))
                        row["predicates"] = predicates
                        if any(p["parameter"] is None for p in predicates):
                            row["gap"] = "unknown_parameter"
                    routes.append(row)
                elif dst in seen:
                    gaps.add("query_cycle")
                elif dst in outgoing:
                    queue.append((dst, path + [i], positions, seen | {dst}))
        if routes or gaps:
            unit["query_paths"] = routes
            unit["query_gaps"] = sorted(gaps)
    return dict(
        schema="akg.query-trace/1", policy=evidence["policy"], ports=evidence["ports"]
    )


def project(unit, raw, catalog):
    """Only expose approved catalog labels to the model. Never include SQL identifiers."""
    options = defaultdict(list)
    for obj in raw["object_types"]:
        key = obj.get("object_type")
        if (
            key not in catalog
            or obj.get("queryable") is not True
            or "query_source" not in obj
        ):
            continue
        source = obj["query_source"]
        if (
            not isinstance(source, dict)
            or set(source) != {"table", "labels"}
            or not isinstance(source["table"], str)
            or not isinstance(source["labels"], dict)
            or not all(
                isinstance(k, str) and v in catalog[key]["fields"]
                for k, v in source["labels"].items()
            )
        ):
            raise ValueError("unknown query catalog field")
        options[source["table"]].append((key, source["labels"]))
    rows = []
    for path in unit["query_paths"]:
        row = dict(path=path["path"], site=path["site"])
        rows.append(row)
        if "gap" in path:
            row["gap"] = path["gap"]
            continue
        matches = options.get(path["table"], [])
        if len(matches) != 1:
            row["gap"] = "ambiguous_table" if matches else "unmatched_table"
            continue
        key, labels = matches[0]
        requested = set(path["columns"]) | {p["column"] for p in path["predicates"]}
        if not requested <= labels.keys():
            row["gap"] = "missing_query_field"
            continue
        row.update(
            term=key,
            fields=[labels[c] for c in path["columns"]],
            predicates=[
                dict(
                    field=labels[p["column"]],
                    op=p["op"],
                    bind=p["bind"],
                    parameter=p["parameter"],
                )
                for p in path["predicates"]
            ],
        )
    return dict(reads=rows, gaps=unit["query_gaps"])
