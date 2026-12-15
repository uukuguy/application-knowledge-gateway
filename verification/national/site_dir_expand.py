"""Resolve candidate metadata from the directory only. Never request records."""

import os
import json
from .site_directory import ROOT
from .site_dir_select import candidates, validate
from verification.probes.guard import check
from analyzer.field import encode
from akg.knowledge import digest


def pages(get, kind, **filters):
    rows = []
    page = 1
    expected = None
    for _ in range(12):
        d = get(
            "search_national_directory",
            kind=kind,
            limit=100,
            page_index=page,
            **filters,
        )
        if expected is None:
            expected = d["reported_count"]
        check(d["reported_count"] == expected, "catalog changed while paging")
        rows.extend(d["rows"])
        if d.get("next_page") is None:
            check(len(rows) == expected, "incomplete directory page set")
            return rows
        check(d["next_page"] > page, "invalid next page")
        page = d["next_page"]
    raise ValueError("directory page budget")


def resolve(get, candidate):
    table = candidate["table"]
    code = candidate["code"]
    matches = [
        t
        for t in pages(get, "tables", query=table)
        if t["TABLE_NAME_ENG"] == table and t["OBJECT_CODE"] == code
    ]
    check(
        len(matches) == 1 and matches[0]["TABLE_NAME_CHN"] == candidate["label"],
        "snapshot/source mismatch",
    )
    fields = pages(get, "fields", table=table)
    check(all(x["TABLE_NAME_ENG"] == table for x in fields), "wrong field table")
    metrics = pages(get, "metrics", object_code=code) if code else []
    check(all(x["OBJ_ID"] == code for x in metrics), "wrong object metrics")
    by_table = pages(get, "metrics", table=table)
    check(all(x["TABLE_NAME_ENG"] == table for x in by_table), "wrong metric table")
    return dict(table=matches[0], fields=fields, metrics=metrics, by_table=by_table)


def main():
    from .site_gateway import directory_get as get

    os.umask(0o077)
    search = json.loads((ROOT / "search.json").read_bytes())
    _, offers = candidates(search)
    audit = json.loads((ROOT / "directory_selection.json").read_bytes())
    check(audit["response_sha"] == digest(audit["response"]), "selection changed")
    rows = audit["response"]["items"]
    validate(rows, offers)
    result = {}
    for pick in rows:
        if pick["index"] < 0:
            continue
        t = offers[str(pick["id"])][pick["index"]]
        if t["table"] in result:
            continue
        try:
            d = resolve(get, t)
        except (ValueError, KeyError) as error:
            print("unresolved", pick["id"], str(error)[:90])
            result[t["table"]] = dict(gap=str(error)[:90])
            continue
        print(pick["id"], t["label"], len(d["fields"]), len(d["metrics"]))
        result[t["table"]] = d
    with (ROOT / "expanded.json").open("xb") as f:
        f.write(encode(result))


if __name__ == "__main__":
    main()
