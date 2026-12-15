"""Read only object and column metadata from the registered local catalog MCP."""

import argparse
import asyncio
import json
import logging
import os
from pathlib import Path
import re
import sys

from akg.knowledge import digest
from workbench.catalog_review import HEX, OBJECT, LABEL, validate
from workbench.settings import Settings

PROVIDER = "epri-catalog"
DISCOVER = PROVIDER + "__discover_business_objects"
DESCRIBE = PROVIDER + "__describe_data_table"


class AcquisitionError(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise AcquisitionError(reason)


def data(response):
    require(response.get("status") == "ok", "metadata request was not complete")
    return response["data"]


def source(response):
    meta = response["provenance"]
    version = data(response)["source_revision"]
    require(
        meta["source_instance"] == "local-business-copy"
        and meta["driver"] == "sqlite"
        and meta.get("data_environment") == "historical_copy"
        and meta["service_instance"]
        and re.fullmatch(r"sqlite-v1:[a-f0-9]{64}", version),
        "expected local SQLite metadata and an explicit source revision",
    )
    return digest(
        [PROVIDER, meta["source_instance"], meta["service_instance"], meta["driver"]]
    ), version.split(":")[1]


def field_type(kind):
    if kind in {"VARCHAR", "CHAR", "TEXT", "VARCHAR2"}:
        return "text"
    if kind in {"INTEGER", "INT", "SMALLINT", "BIGINT"}:
        return "integer"
    if kind in {"DECIMAL", "NUMERIC", "DOUBLE", "FLOAT", "REAL"}:
        return "decimal"
    if kind in {"DATE", "DATETIME", "TIMESTAMP"}:
        return "date"
    return "other"


def reference(column):
    links = column["declared_links"]
    if not links:
        return "key" if column["gateway_relations"] else "none"
    if len(links) != 1 or links[0]["target_key_exists"] is not True:
        return "unresolved"
    return "code" if links[0]["target_key"] == "CODE" else "key"


def project(obj, table):
    ref = obj["exploration"]["table"]
    key = obj["object_type"]
    require(
        table["table_ref"] == ref
        and table["readable"] is True
        and table["metadata_complete"] is True
        and table["physical_schema_verified"] is True
        and key in {r["object_type"] for r in table["registered_business_objects"]},
        "catalog table or object scope mismatch",
    )
    columns = []
    for row in table["columns"]:
        definitions = row["business_definitions"]
        label = None
        if len(definitions) == 1 and row["semantic_status"] == "declared":
            title = definitions[0]["PROPERTY_NAME_CHN"]
            if isinstance(title, str) and LABEL.fullmatch(title) and title.strip():
                label = title
        columns.append(
            dict(
                label=label,
                type=field_type(row["data_type"]),
                ref=digest([PROVIDER, ref, row["name"]]),
                primary=table["primary_key"] == [row["name"]],
                reference=reference(row),
            )
        )
    return dict(
        id=key, label=obj["label"], ref=digest([PROVIDER, ref]), columns=columns
    )


def contract(response):
    info = data(response)
    revision = info["contract_revision"]
    tools = {
        t["name"]
        for t in info["tools"]
        if t.get("selection", {}).get("provider_id") == PROVIDER
    }
    require(
        HEX.fullmatch(revision) and {DISCOVER, DESCRIBE} <= tools,
        "catalog service not available in the selected gateway",
    )
    return revision


async def collect(call, selected):
    """The set of callable tools is fixed. The adapter never accepts a query or a URL."""
    require(
        0 < len(selected) <= 32
        and len(set(selected)) == len(selected)
        and all(OBJECT.fullmatch(k) for k in selected),
        "expected distinct catalog object types",
    )
    revision = contract(await call("discover_gateway", {}))
    for tool in (DISCOVER, DESCRIBE):
        schema = data(
            await call(
                "describe_gateway_contract",
                dict(
                    tool_name=tool, section="input_schema", expected_revision=revision
                ),
            )
        )
        require(
            schema["contract_revision"] == revision
            and schema["name"] == tool
            and "expected_data_environment" in schema["input_schema"]["properties"]
            and set(schema["input_schema"].get("required", []))
            == ({"table"} if tool == DESCRIBE else set()),
            "incompatible metadata contract",
        )
    expected = dict(expected_data_environment="historical_copy")
    catalog = await call(DISCOVER, expected)
    origin = source(catalog)
    items = data(catalog)["object_types"]
    objects = []
    for key in sorted(selected):
        choices = [obj for obj in items if obj["object_type"] == key]
        require(
            len(choices) == 1 and choices[0]["queryable"] is True,
            "unknown or ambiguous object",
        )
        obj = choices[0]
        response = await call(
            DESCRIBE, dict(expected, table=obj["exploration"]["table"])
        )
        require(source(response) == origin, "catalog source changed during acquisition")
        objects.append(project(obj, data(response)))
    require(source(await call(DISCOVER, expected)) == origin, "catalog source changed")
    require(
        contract(await call("discover_gateway", {})) == revision,
        "gateway contract changed",
    )
    result = dict(
        schema="akg.catalog-projection/1",
        provider=PROVIDER,
        origin="sqlite_snapshot",
        source=origin[0],
        snapshot=origin[1],
        contract=revision,
        objects=objects,
    )
    validate(result)
    return result


async def local_session(operation):
    # This optional SDK is isolated to acquisition, absent from the scanner, wheel and UI.
    import httpx
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    root = Path(os.environ.get("AKG_DIR", Path.home() / ".config/akg/local-dev"))
    settings = Settings("local-dev", root / "private", root / "state", os.environ)
    gateway = settings.target("gateway", settings.selection["gateway"])
    require(
        gateway["id"] == "local-integration" and gateway["available"],
        "select the configured local-integration gateway in local-dev",
    )
    async with (
        asyncio.timeout(120),
        httpx.AsyncClient(
            headers={"Authorization": gateway["authorization"]},
            timeout=20.0,
            follow_redirects=False,
            trust_env=False,
        ) as http,
        streamable_http_client(gateway["url"], http_client=http) as (read, write, _),
        ClientSession(read, write) as session,
    ):
        await session.initialize()

        async def call(name, arguments):
            reply = await session.call_tool(name, arguments)
            require(not reply.isError, "gateway rejected a read request")
            if reply.structuredContent is not None:
                return reply.structuredContent
            require(
                len(reply.content) == 1 and reply.content[0].type == "text",
                "unexpected response",
            )
            return json.loads(reply.content[0].text)

        return await operation(call)


async def fetch(selected):
    return await local_session(lambda call: collect(call, selected))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--types", nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    try:
        output = args.out.resolve()
        require(
            not output.is_relative_to(Path(__file__).resolve().parents[1]),
            "use a private output outside the repository",
        )
        require(
            not args.out.exists() and not args.out.is_symlink(), "use a new output path"
        )
        result = asyncio.run(fetch(args.types))
        with args.out.open("x", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False)
        print(
            json.dumps(
                dict(
                    revision=digest(result),
                    objects=len(result["objects"]),
                    columns=sum(len(o["columns"]) for o in result["objects"]),
                )
            )
        )
    except Exception as exc:
        # An SDK failure may contain transport details or provider data.
        while isinstance(exc, ExceptionGroup) and len(exc.exceptions) == 1:
            exc = exc.exceptions[0]
        reason = str(exc) if isinstance(exc, AcquisitionError) else type(exc).__name__
        print("Catalog acquisition stopped:", reason, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
