"""Fixed historical projections. The optional gateway path is a same-source comparison."""

from dataclasses import dataclass
import re

from akg.knowledge import digest
from analyzer.snapshot_catalog import (
    DISCOVER,
    DESCRIBE,
    PROVIDER,
    data,
    local_session,
    project,
    source,
)
from .akg_line_selector import ID_PATTERN, MAX_ID_LENGTH
from .guard import check

QUERY = "epri-query"
PREPARE = QUERY + "__prepare_data_query"
EXECUTE = QUERY + "__execute_data_query"
TABLE = QUERY + "__describe_data_table"
OBJECTS = {"stations": "common_station", "circuits": "line"}
REQUIRED = {
    DISCOVER,
    DESCRIBE,
    TABLE,
    PREPARE,
    EXECUTE,
    PROVIDER + "__describe_service",
    QUERY + "__describe_service",
}


@dataclass(repr=False)
class Sample:
    """Ephemeral rows and same-snapshot dictionary. Only evidence can be saved."""

    rows: tuple
    evidence: dict
    batches: tuple
    kv_by_code: dict | None
    catalog_object: dict | None = None
    catalog_fields: tuple = ()

    @property
    def lines(self):
        check(self.kv_by_code is not None, "line sample required")
        return [
            dict(line_id=uid, voltage_kv=self.kv_by_code[code])
            for uid, code in self.rows
        ]

    @property
    def voltages(self):
        if self.kv_by_code is None:
            return ()
        return tuple(sorted({self.kv_by_code[code] for _, code in self.rows}))

    @property
    def inputs(self):
        # Only the synthetic JVM callers require the original text wire format.
        if self.kv_by_code is None:
            return {"stations": ";".join(f"{uid},{name}" for uid, name in self.rows)}
        return {
            "lines": ";".join(
                f"{uid},{self.kv_by_code[code]}" for uid, code in self.rows
            )
        }


def scope(response):
    obj = data(response)
    published = {
        t["name"]
        for t in obj["tools"]
        if t.get("selection", {}).get("provider_id") == t["name"].split("__")[0]
    }
    check(
        REQUIRED <= published
        and re.fullmatch("[0-9a-f]{64}", obj["contract_revision"]),
        "required services unavailable",
    )
    check(
        any(
            s.get("source_id") == "local-business-copy"
            and s.get("driver") == "sqlite"
            and s.get("data_environment") == "historical"
            for s in obj["data_sources"]
        ),
        "historical environment required",
    )
    return obj["contract_revision"]


def cell(value, *, line_id=False):
    # The line operator counts characters. Only the JVM adapter bounds an
    # encoded line batch. The station fixture keeps its separate cell budget.
    if (
        not isinstance(value, str)
        or not value.strip()
        or any(0xD800 <= ord(c) <= 0xDFFF for c in value)
        or (not line_id and len(value.encode()) > 240)
    ):
        return False
    if line_id:
        return (
            len(value) <= MAX_ID_LENGTH and re.fullmatch(ID_PATTERN, value) is not None
        )
    return not re.search("[,;:\\x00-\\x1f\\x7f]", value)


def integer_kv(label):
    # A code, a decimal, a range or an unqualified number does not determine an integer kV.
    m = (
        re.fullmatch(
            r"([1-9][0-9]{0,3})[ \t]*(?:kV|千伏)", label.strip(), re.I | re.ASCII
        )
        if isinstance(label, str)
        else None
    )
    return int(m[1]) if m else None


async def acquire(call, name, limit):
    check(
        name in OBJECTS and type(limit) is int and 1 <= limit <= 32,
        "outside local probe scope",
    )
    revision = scope(await call("discover_gateway", {}))
    for tool in [PREPARE, EXECUTE]:
        spec = data(
            await call(
                "describe_gateway_contract",
                dict(
                    tool_name=tool, section="input_schema", expected_revision=revision
                ),
            )
        )
        check(
            spec["name"] == tool
            and spec["provider_id"] == QUERY
            and spec["contract_revision"] == revision
            and {"request", "expected_data_environment"}
            <= set(spec["input_schema"]["properties"])
            and (
                tool != EXECUTE
                or "expected_query_ref" in spec["input_schema"]["properties"]
            ),
            "incompatible read contract",
        )
    sample = await collect(call, name, limit, revision, "gateway_mcp")
    check(scope(await call("discover_gateway", {})) == revision, "gateway changed")
    return sample


async def collect(transport, name, limit, revision, access, *, with_catalog=False):
    async def call(operation, args):
        if not operation.endswith("__describe_service"):
            args = dict(args, expected_data_environment="historical_copy")
        return await transport(operation, args)

    check(
        name in OBJECTS and type(limit) is int and 1 <= limit <= 32,
        "outside local probe scope",
    )
    services = {}
    for provider in (PROVIDER, QUERY):
        reply = await call(provider + "__describe_service", {})
        info = data(reply)
        prov = reply["provenance"]
        check(
            info["source_instance"] == prov["source_instance"] == "local-business-copy"
            and prov["driver"] == "sqlite"
            and prov["data_environment"]
            == info["data_environment"]
            == "historical_copy"
            and info["environment_basis"] == "service_configuration"
            and info["read_only_api"] is True
            and info["raw_sql"] is False
            and info["service_instance"] == prov["service_instance"]
            and info["service_instance"],
            "unverified service",
        )
        services[provider] = info["service_instance"]
    check(
        len(set(services.values())) == 2, "expected separate query and catalog services"
    )
    listing = await call(DISCOVER, {})
    identity, snapshot = source(listing)

    def validate(reply, provider):
        check(
            reply["provenance"]["service_instance"] == services[provider]
            and reply["provenance"]["data_environment"] == "historical_copy"
            and source(reply)[1] == snapshot,
            "different source or revision",
        )
        return data(reply)

    entries = [
        item
        for item in validate(listing, PROVIDER)["object_types"]
        if item["object_type"] == OBJECTS[name] and item["queryable"] is True
    ]
    check(len(entries) == 1, "unresolved object")
    ref = entries[0]["exploration"]["table"]

    catalog_object = None

    async def metadata(table, fields, primary):
        nonlocal catalog_object
        descriptions = []
        for tool, provider in [(DESCRIBE, PROVIDER), (TABLE, QUERY)]:
            tb = validate(await call(tool, dict(table=table)), provider)
            check(
                tb["table_ref"] == table
                and tb["readable"] is True
                and tb["primary_key"] == [primary],
                "unverified table",
            )
            if provider == PROVIDER:
                check(
                    tb["physical_schema_verified"] is True
                    and tb["metadata_complete"] is True,
                    "incomplete catalog metadata",
                )
                if with_catalog and table == ref:
                    catalog_object = project(entries[0], tb)
            cols = {c["name"]: c for c in tb["columns"]}
            check(
                len(cols) == len(tb["columns"]) and set(fields) <= set(cols),
                "missing projection",
            )
            descriptions.append(cols)
        a, b = descriptions
        check(
            all(a[k]["data_type"] == b[k]["data_type"] for k in fields),
            "different field contracts",
        )
        return a

    receipts = []
    batches = []

    async def read(table, fields, cap, filters):
        check(len(receipts) < 2, "source call budget")
        columns = ["t." + f for f in fields]
        request = dict(table=table, columns=columns, limit=cap)
        if filters:
            request["filters"] = filters
        prep = validate(await call(PREPARE, dict(request=request)), QUERY)
        check(
            prep["execution_allowed"] is True
            and prep["query_executed"] is False
            and prep["query_ref"],
            "read denied",
        )
        result = validate(
            await call(
                EXECUTE, dict(request=request, expected_query_ref=prep["query_ref"])
            ),
            QUERY,
        )
        rows = result["rows"]
        check(
            result["query_executed"] is True
            and result["query_ref"] == prep["query_ref"]
            and len(rows) == result["returned_rows"] <= cap
            and type(result["truncated"]) is bool
            and type(result["whole_result_returned"]) is bool
            and result["whole_result_returned"] != result["truncated"]
            and all(set(row) == set(columns) for row in rows),
            "invalid projection",
        )
        # Keep a transient comparison of the request and all projected rows,
        # including skipped rows and dictionary values. Never persist that digest.
        batches.append(digest([request, rows]))
        receipts.append(
            dict(
                reference=digest(result["query_ref"]),
                limit=cap,
                rows=len(rows),
                truncated=result["truncated"],
                fields=fields,
            )
        )
        return [tuple(row[k] for k in columns) for row in rows]

    stations = name == "stations"
    fields = ["ID", "NAME" if stations else "VOLTAGE_TYPE"]
    cols = await metadata(ref, fields, "ID")
    if not stations:
        links = cols["VOLTAGE_TYPE"]["declared_links"]
        check(
            len(links) == 1
            and links[0]["target_key"] == "CODE"
            and links[0]["target_label"] == "NAME"
            and all(
                links[0][f] is True
                for f in ("target_readable", "target_key_exists", "target_label_exists")
            ),
            "no verified voltage reference",
        )
        dictionary = links[0]["target_table"]
        check(dictionary != ref, "ambiguous dictionary")
        await metadata(dictionary, ["CODE", "NAME"], "CODE")
    rows = await read(ref, fields, limit, [])
    check(rows and len({r[0] for r in rows}) == len(rows), "no distinct source rows")
    labels = {}
    if not stations:
        selected = sorted({code for _, code in rows if type(code) is int})
        check(selected, "no integer reference")
        mapping = await read(
            dictionary,
            ["CODE", "NAME"],
            len(selected) + 1,
            [dict(field="t.CODE", op="in", value=selected)],
        )
        check(
            not receipts[-1]["truncated"]
            and all(type(k) is int and k in selected for k, _ in mapping)
            and len({k for k, _ in mapping}) == len(mapping),
            "ambiguous or incomplete dictionary result",
        )
        labels = {k: integer_kv(v) for k, v in mapping}
    used = []
    gaps = {"unrepresentable": 0, "unresolved_voltage": 0}
    for uid, val in rows:
        if not cell(uid, line_id=not stations) or stations and not cell(val):
            gaps["unrepresentable"] += 1
        elif not stations and (type(val) is not int or not labels.get(val)):
            gaps["unresolved_voltage"] += 1
        else:
            used.append((uid, val))
    check(used, "no compatible input")
    last = await call(DISCOVER, {})
    validate(last, PROVIDER)
    check(source(last) == (identity, snapshot), "source changed")
    return Sample(
        tuple(used),
        dict(
            kind="sqlite_snapshot",
            provider=QUERY,
            access=access,
            object=OBJECTS[name],
            contract=revision,
            snapshot=snapshot,
            identity=identity,
            environment="historical_copy",
            query_instance=digest([QUERY, services[QUERY]]),
            receipts=receipts,
            accepted=len(used),
            skipped=gaps,
            transaction_verified=False,
            historical_validity_verified=False,
        ),
        tuple(batches),
        None if stations else labels,
        catalog_object,
        tuple(digest([PROVIDER, ref, f]) for f in fields) if with_catalog else (),
    )


async def sample(name, limit):
    return await local_session(lambda call: acquire(call, name, limit))


def pair(direct, gateway):
    """Compare the actual inputs, preserving both service-specific query references."""
    a, b = direct.evidence, gateway.evidence
    keys = ("provider", "environment", "object", "snapshot", "accepted", "skipped")
    check(
        a["access"] == "in_process"
        and b["access"] == "gateway_mcp"
        and all(a[k] == b[k] for k in keys)
        and a["environment"] == "historical_copy",
        "different sources or projections",
    )
    check(
        direct.batches
        and len(direct.batches) == len(a["receipts"]) == len(b["receipts"])
        and direct.batches == gateway.batches
        and direct.rows == gateway.rows
        and direct.kv_by_code == gateway.kv_by_code
        and direct.voltages == gateway.voltages,
        "different backend and gateway samples",
    )
    for lhs, rhs in zip(a["receipts"], b["receipts"], strict=True):
        check(
            all(lhs[k] == rhs[k] for k in ("fields", "limit", "truncated", "rows"))
            and (
                a["query_instance"] != b["query_instance"]
                or lhs["reference"] == rhs["reference"]
            ),
            "different queries at the same instance",
        )
    a.update(
        paired_contract=b["contract"],
        paired_instance=b["query_instance"],
        paired_references=[r["reference"] for r in b["receipts"]],
    )
