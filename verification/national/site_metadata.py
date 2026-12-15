"""Optional business metadata extension, bound to an existing portable snapshot."""

from datetime import datetime, timezone
import re
from akg.knowledge import digest
from analyzer.field import encode
from verification.probes.guard import check
from .site_bus_catalog import collect
from .site_portable import ROOT, read, write, public_schema, portable_catalog


def capture():
    from .site_gateway import get, req

    base = read(ROOT / "capture.json")["catalog"]

    def scan():
        data = dict(
            types=[], metrics=[], pages=[], start=datetime.now(timezone.utc).isoformat()
        )

        def call(name, **kw):
            x = get(name, **kw)
            if name == "search_national_directory":
                data[kw["kind"]].extend(x["rows"])
                data["pages"].append(
                    [
                        kw["kind"],
                        kw["page_index"],
                        len(x["rows"]),
                        x["read_from"],
                        x["transaction_snapshot_verified"],
                    ]
                )
            else:
                data[name] = x
            return x

        if collect(call) != base:
            raise ValueError("source drift")
        return data

    a = scan()
    b = scan()
    check(
        all(
            a[k] == b[k]
            for k in (
                "types",
                "metrics",
                "discover_national_bus",
                "discover_national_measurements",
            )
        ),
        "metadata drift",
    )
    a["end"] = datetime.now(timezone.utc).isoformat()
    a["tools"] = [x for x in req("tools/list", {})["tools"] if "national" in x["name"]]
    write("extended-source.json", a)

    revision = None
    controls = {}
    for k in ("types", "metrics"):
        rows = []
        for page in range(32):
            kw = dict(kind=k, offset=len(rows), limit=100)
            if revision is not None:
                kw.update(expected_revision=revision)
            r = get("search_gateway_national_catalog", **kw)
            if revision is None:
                revision = r["revision"]
            check(revision == r["revision"], "index changed")
            rows.extend(z["attributes"] for z in r["rows"])
            if r["next_offset"] is None:
                break
            check(r["next_offset"] == len(rows), "index gap")
        check(r["next_offset"] is None, "incomplete index")
        ref = [{f: v for f, v in x.items() if f != "measurement_method"} for x in a[k]]
        controls[k] = dict(
            count=len(rows),
            pages=page + 1,
            same_order=rows == ref,
            same_set=sorted(map(digest, rows)) == sorted(map(digest, ref)),
        )
    print(controls)
    write("index-control.json", controls)


def fields():
    from .site_gateway import get

    a = read(ROOT / "extended-source.json")
    names = list(
        dict.fromkeys(r["TABLE_NAME_ENG"] for r in a["metrics"] if r["TABLE_NAME_ENG"])
    )
    check(
        all(
            v["model_table"] in names
            for v in a["discover_national_measurements"]["methods"].values()
        ),
        "unresolved method model",
    )
    revision = None

    def rows(kind, **filters):
        nonlocal revision
        values = []
        for i in range(128):
            opts = dict(kind=kind, limit=100, offset=len(values), **filters)
            if revision is not None:
                opts["expected_revision"] = revision
            page = get("search_gateway_national_catalog", **opts)
            if revision is None:
                revision = page["revision"]
            check(page["revision"] == revision, "index changed")
            values.extend(r["attributes"] for r in page["rows"])
            if page["next_offset"] is None:
                return values
            check(page["next_offset"] == len(values) and page["rows"], "page gap")
        raise ValueError("budget exceeded")

    for k in ("types", "metrics"):
        check(
            rows(k)
            == [
                {f: v for f, v in x.items() if f != "measurement_method"} for x in a[k]
            ],
            "index drift",
        )
    tables = rows("tables")
    models = {}
    for name in names:
        fs = rows("fields", table=name)
        check(all(f["TABLE_NAME_ENG"] == name for f in fs), "wrong field owner")
        models[name] = dict(
            fields=fs, labels=[x for x in tables if x["TABLE_NAME_ENG"] == name]
        )
    print(
        len(tables),
        len(models),
        sum(len(x["fields"]) for x in models.values()),
        sum(bool(x["fields"]) for x in models.values()),
        sum(bool(x["labels"]) for x in models.values()),
    )
    write("model-source.json", models)


def extension(a, controls, packet, models):
    b = a["discover_national_bus"]
    m = a["discover_national_measurements"]
    cat = dict(
        types=a["types"],
        metrics=a["metrics"],
        methods=m["methods"],
        map_version=b["business_map"]["version"],
    )
    check(portable_catalog(cat) == packet["catalog"], "wrong base")
    tables = {}

    def table(name):
        if not name:
            return None
        return tables.setdefault(name, "R%04d" % (len(tables) + 1))

    def redact(x):
        if isinstance(x, str):
            return re.sub(
                r"SG_[A-Za-z0-9_]+", lambda match: table(match.group()), x
            ).replace("national-sg", "[provider]")
        if isinstance(x, list):
            return [redact(v) for v in x]
        if isinstance(x, dict):
            return {k: redact(v) for k, v in x.items()}
        return x

    def subset(row, keys):
        return {k: row[k] for k in keys.split()}

    def group(mapping, value):
        if not value:
            return None
        return mapping.setdefault(value, len(mapping) + 1)

    groups, owners = {}, {}
    types = {
        dst["CODE"]: subset(src, "NAME_ENG CATEGORY")
        for src, dst in zip(a["types"], packet["catalog"]["types"], strict=True)
    }
    metrics = {
        dst["MEAS_ID"]: dict(
            **subset(src, "DESCR GEN_TYPE MEAS_TYPE"),
            MEAS_GROUP=group(groups, src["MEAS_ID"]),
            OWNER_GROUP=group(owners, src["OWNER"]),
            TABLE_ALIAS=table(src["TABLE_NAME_ENG"]),
        )
        for src, dst in zip(a["metrics"], packet["catalog"]["metrics"], strict=True)
    }
    aliases = {
        r["CODE"]: dst["CODE"]
        for r, dst in zip(a["types"], packet["catalog"]["types"], strict=True)
    }
    catalog_models = {}
    field_groups = {}
    check(set(models) == set(tables), "incomplete model catalog")
    for name, model in models.items():
        (label,) = model["labels"]
        check(
            label["TABLE_NAME_ENG"] == name
            and model["fields"]
            and all(f["TABLE_NAME_ENG"] == name for f in model["fields"]),
            "wrong model",
        )
        catalog_models[table(name)] = dict(
            object_code=aliases[label["OBJECT_CODE"]],
            name=label["TABLE_NAME_CHN"],
            fields=[
                dict(
                    label=f["PROPERTY_NAME_CHN"],
                    data_type=f["DATA_TYPE"],
                    field_group=group(field_groups, f["PROPERTY_NAME_ENG"]),
                )
                for f in model["fields"]
            ],
        )
    bus = subset(
        b,
        "business_map rules budgets measurement_quality_semantics query_modes organization_model agent_guidance",
    )
    measurement = subset(
        m, "organization_model workflow data_source_rule object_models methods"
    )
    contracts = {
        t["name"]: public_schema(subset(t, "inputSchema outputSchema"))
        for t in a["tools"]
    }
    check(
        all(contracts[k] == v for k, v in packet["metadata"]["contracts"].items()),
        "contract drift",
    )
    result = dict(
        format="bus-metadata/1",
        snapshot=digest(packet),
        types=types,
        metrics=metrics,
        models=catalog_models,
        bus=redact(bus),
        measurement=redact(measurement),
        contracts=contracts,
        checks=controls,
        start=a["start"],
        end=a["end"],
        pages=a["pages"],
    )
    check(
        not re.search(
            r"https?://|(?:\d{1,3}\.){3}\d{1,3}|/Users/|/data/|Bearer |password|api_key|secret|(?<!\w)\d{11,}(?!\w)|SG_[A-Z]",
            encode(result).decode(),
            re.I,
        ),
        "inspect metadata",
    )
    return result


def export():
    data = extension(
        read(ROOT / "extended-source.json"),
        read(ROOT / "index-control.json"),
        read(ROOT / "snapshot.json"),
        read(ROOT / "model-source.json"),
    )
    write("business-metadata.json", data)
    print(
        digest(data), len(data["contracts"]), len(data["types"]), len(data["metrics"])
    )


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("action", choices=("capture", "fields", "export"))
    {"capture": capture, "fields": fields, "export": export}[p.parse_args().action]()
