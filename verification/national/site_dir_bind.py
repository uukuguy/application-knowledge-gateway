"""Freeze discovery before optionally joining a separately acquired window."""

import os
from analyzer.field import encode
from akg.knowledge import digest
from verification.probes.guard import check
from .site_layers import layered_packet, assess, classify, infer_objects
from .site_directory import ROOT, inputs, query_terms
from .site_dir_select import candidates, choose
from .site_dir_search import load_query
from .site_dir_review import load, evaluate, packet, project, scoped


def link_event(catalog, search, expanded, event):
    if not event:
        return None
    reads = [
        row
        for row in search["request"]["items"]
        if row["method"] == event["method"] and row["key"] == event["source"]
    ]
    if len(reads) != 1:
        return None
    table = search["routes"].get(event["method"], {}).get("model_table")
    objects = [
        o
        for o in catalog["object_types"]
        if o["object_type"] == table and event["method"] in o["aliases"]
    ]
    if len(objects) != 1:
        return None
    names = objects[0]["field_labels"]
    matches = [
        m
        for m in scoped(expanded[table])
        if m["MEAS_ID"] == event["metric_id"] and "指标 " + m["NAME_CHN"] in names
    ]
    return event if len(matches) == 1 else None


def freeze(search, expanded, req, results):
    catalog = project(req, results)
    by_id = {r["id"]: r for r in results}
    evidence = []
    for item in req["items"]:
        r = by_id[item["id"]]
        evidence.append(
            dict(
                site=item["id"],
                consumers=item["consumers"],
                key=item["key"],
                table=item["table"],
                label=item["object_label"],
                route=item["route"],
                review=r["decision"],
                basis=r["basis"],
                scope="目录检索线索，未证明应用读取此表或列序。abstain 仅用于列出歧义，不能据此认定归属。",
            )
        )
        if "relevance" in r:
            evidence[-1].update(
                concept=r["concept"],
                object_basis=r["object_basis"],
                relevance=r["relevance"],
                table_fit=r["fit"],
                field_hypotheses=r["hints"],
                truncated=r["truncated"],
                scope="对象是推测，unknown 仅列缺口。abstain 只针对物理表，不否定对象。字段线索不证明列序或实际读取。",
            )
    return dict(
        catalog=catalog,
        methods=search["routes"],
        model="deepseek-v41",
        gateway="dky3-trial",
        directory_evidence=evidence,
        search_revision=search["revision"],
        search_digest=digest(search),
        expansion_digest=digest(expanded),
    )


def build_receipt():
    search, expanded = load("search"), load("expanded")
    check(load_query() == search["request"], "different scan or queries")
    query_terms(inputs(load("build/report")), replay=True)
    tasks, _ = candidates(search)
    selected = choose(tasks, replay=True)
    if (ROOT / "directory_fit.json").exists():
        check(not (ROOT / "directory_review.json").exists(), "mixed directory reviews")
        review_name = "directory_fit"
        request = layered_packet(
            search, expanded, selected, infer_objects(search, replay=True)
        )
        rows = classify(request, assess(request, replay=True))
    else:
        review_name = "directory_review"
        request = packet(search, expanded, selected)
        rows = evaluate(request, replay=True)
    receipt = freeze(search, expanded, request, rows)
    check(load("catalog") == receipt["catalog"], "changed catalog")
    receipt["directory_audits"] = {
        name: digest(load(name))
        for name in ("directory_queries", "directory_selection", review_name)
    }
    if review_name == "directory_fit":
        receipt["directory_audits"]["directory_objects"] = digest(
            load("directory_objects")
        )
    event = load("window") if (ROOT / "window.json").exists() else None
    receipt["observation"] = link_event(receipt["catalog"], search, expanded, event)
    return receipt


def main():
    os.umask(0o077)
    receipt = build_receipt()
    with (ROOT / "site.json").open("xb") as f:
        f.write(encode(receipt))
    print(
        "independent catalog",
        len(receipt["directory_evidence"]),
        len(receipt["catalog"]["object_types"]),
        "window",
        bool(receipt["observation"]),
    )


if __name__ == "__main__":
    main()
