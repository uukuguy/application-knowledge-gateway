"""Fixed-window control only. Excluded from discovery bundles."""

import json
import os
from pathlib import Path
import time
from decimal import Decimal, ROUND_HALF_EVEN
from datetime import datetime

if __package__:
    from .site_gateway import get, cfg, m


def measure():
    from types import SimpleNamespace

    goas = os.environ.get("GOAS_SOURCE") == "units"
    folder = Path("/state/goas-trial" if goas else "/state/pulse-trial")
    if (folder / "read.json").exists():
        raise FileExistsError("window already captured")
    method = os.environ["GOAS_METHOD" if goas else "PULSE_METHOD"]
    assert method == "GeneratorDevMeasure"
    table = "SG_DEV_GENERATOR_B"
    metric = "00002001" if goas else os.environ["PULSE_METRIC"]
    assert metric == "00002001"
    catalog = get(
        "search_national_directory", kind="metrics", table=table, query=metric, limit=3
    )
    assert (
        len(catalog["rows"]) == 1
        and catalog["rows"][0]["MEAS_ID"] == metric
        and catalog["rows"][0]["TABLE_NAME_ENG"] == table
    )
    row = get(
        "query_national_model_records",
        domain="generation",
        table=table,
        columns=["ID"],
        page_size=1,
    )
    obj = row["codes"][0]["ID"] or row["rows"][0]["ID"]
    params = dict(
        method=method,
        object_ids=[obj],
        metric_id=metric,
        start_time="2021-01-05T00:00:00+08:00",
        end_time="2021-01-05T00:10:00+08:00",
        sample_minutes=1,
    )
    dis = get("discover_national_measurements", lookup_source=True, **params)

    source = os.environ["AKG_TRIAL_SOURCE"]
    matches = [r for r in dis["candidate_bindings"] if r["data_source_id"] == source]
    assert dis["source_key_scan_complete"] and len(matches) == 1, (
        "historical source not confirmed"
    )
    p = get(
        "prepare_national_measurement_query",
        data_source_id=source,
        max_source_calls=1,
        **params,
    )
    job = p["job_id"]
    state = get("fetch_national_measurements", job_id=job, background=True, max_calls=1)
    for _ in range(60):
        if state["state"] in ("succeeded", "failed", "cancelled", "budget_exhausted"):
            break
        time.sleep(0.5)
        state = get("get_national_measurement_query", job_id=job)

    assert (
        state["state"] == "succeeded"
        and state["point_count"] == 10
        and state["source_calls"] == 1
    )
    data = get("read_national_measurements", job_id=job, limit=10)
    rows = sorted(data["points"], key=lambda p: p["time"])
    assert len(rows) == 10 and len({p["series"] for p in rows}) == 1
    start = int(datetime.fromisoformat(params["start_time"]).timestamp()) * 1000
    values = []
    for i, point in enumerate(rows):
        meta = point["source_metadata"]
        assert (
            meta["object_id"] == obj
            and meta["metric_id"] == metric
            and meta["data_source_id"] == source
        )
        assert (
            meta["source_time_ms"] == start + 60000 * i
            and meta["source_flag"] == 1
            and point["quality"] == "valid"
        )
        value = Decimal(str(point["value"]))
        assert value.is_finite() and value == Decimal(str(meta["raw_value"]))
        if not goas:
            scaled = int((value * 100).to_integral_value(rounding=ROUND_HALF_EVEN))
            assert abs(scaled) <= 1000000000
            values.append(scaled)
    (objdef,) = [
        a
        for a in get("search_national_directory", kind="tables", query=table, limit=10)[
            "rows"
        ]
        if a["TABLE_NAME_ENG"] == table
    ]
    definition = catalog["rows"][0]
    assert (
        definition["OBJ_ID"] == objdef["OBJECT_CODE"]
        and dis["methods"][method]["model_table"] == table
    )
    projection = dict(
        source="dky3-trial/epri-national-dispatch-bus",
        object_types=[
            dict(
                object_type=table,
                label=objdef["TABLE_NAME_CHN"],
                aliases=[method],
                queryable=True,
                field_labels=[definition["NAME_CHN"]],
            )
        ],
    )
    folder.mkdir(mode=0o700, exist_ok=True)
    with (folder / "read.json").open("x") as f:
        json.dump(dict(state=state, rows=rows, catalog=projection), f)
    if not goas:
        print(",".join(map(str, values)))
    return SimpleNamespace(
        folder=folder,
        projection=projection,
        dis=dis,
        get=get,
        metric=metric,
        state=state,
        m=m,
        cfg=cfg,
    )


if __name__ == "__main__":
    measure()
