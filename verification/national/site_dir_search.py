"""Read-only national directory search. No telemetry requests or fixture bindings."""

from collections import defaultdict
import json
import os
import re
from analyzer.field import encode
from akg.knowledge import digest
from verification.probes.guard import check
from .site_directory import ROOT, inputs


def load_query():
    data = inputs(json.loads((ROOT / "build/report.json").read_bytes()))
    audit = json.loads((ROOT / "directory_queries.json").read_bytes())
    check(
        audit["model"] == "deepseek-v41"
        and digest(audit["response"]) == audit["response_sha"],
        "unverified queries",
    )
    rows = {r["id"]: r["terms"] for r in audit["response"]["items"]}
    check(set(rows) == {r["id"] for r in data["items"]}, "query coverage")
    for item in data["items"]:
        item["terms"] = list(
            dict.fromkeys(
                q for q in rows[item["id"]] if re.fullmatch(r"[\u4e00-\u9fff]{2,8}", q)
            )
        )
    return data


def search(get, queries):
    index = defaultdict(dict)
    revision = None
    for kind in ("types", "tables", "metrics", "fields"):
        for start in range(0, len(queries), 4):
            batch = queries[start : start + 4]
            args = dict(expected_revision=revision) if revision else {}
            data = get(
                "search_gateway_national_catalog",
                kind=kind,
                queries=batch,
                limit=12,
                **args,
            )
            if revision is None:
                revision = data["revision"]
            check(
                data["revision"] == revision
                and [h["query"] for h in data["query_hits"]] == batch,
                "catalog changed or incomplete",
            )
            for hit in data["query_hits"]:
                index[hit["query"]][kind] = dict(
                    rows=[r["attributes"] for r in hit["rows"]],
                    next_offset=hit["next_offset"],
                )
    return dict(revision=revision, hits=dict(index))


def extend_objects(get, result):
    """One additional page per truncated type/table query, pinned to the first page."""
    for kind in ("types", "tables"):
        pending = defaultdict(list)
        for query, hit in result["hits"].items():
            offset = hit[kind]["next_offset"]
            if offset is not None:
                check(type(offset) is int and offset > 0, "bad catalog offset")
                pending[offset].append(query)
        for offset, queries in pending.items():
            for start in range(0, len(queries), 4):
                batch = queries[start : start + 4]
                page = get(
                    "search_gateway_national_catalog",
                    kind=kind,
                    queries=batch,
                    limit=12,
                    offset=offset,
                    expected_revision=result["revision"],
                )
                check(
                    page["revision"] == result["revision"]
                    and [h["query"] for h in page["query_hits"]] == batch,
                    "changed catalog page",
                )
                for hit in page["query_hits"]:
                    dest = result["hits"][hit["query"]][kind]
                    next_offset = hit["next_offset"]
                    check(
                        next_offset is None
                        or type(next_offset) is int
                        and next_offset > offset,
                        "nonadvancing offset",
                    )
                    rows = [r["attributes"] for r in hit["rows"]]
                    check(not rows or rows != dest["rows"], "repeated catalog page")
                    dest["rows"].extend(rows)
                    dest["next_offset"] = next_offset
                    dest["page_offset"] = offset


def main():
    from .site_gateway import directory_get as get

    os.umask(0o077)
    data = load_query()
    queries = list(dict.fromkeys(q for row in data["items"] for q in row["terms"]))
    result = search(get, queries)
    extend_objects(get, result)
    result["routes"] = get("discover_national_measurements")["methods"]
    result["request"] = data
    with (ROOT / "search.json").open("xb") as stream:
        stream.write(encode(result))
    print("queries", len(queries), "revision", result["revision"][:12])
    for kind in ("types", "tables", "fields", "metrics"):
        print(
            kind,
            sum(bool(x[kind]["rows"]) for x in result["hits"].values()),
            sum(bool(x[kind]["next_offset"]) for x in result["hits"].values()),
        )


if __name__ == "__main__":
    main()
