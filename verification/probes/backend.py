"""Local SQLite only. Use the two independent backends in-process, with no MCP transport."""

import json
import os
from pathlib import Path
import re

from akg.knowledge import digest
from .local import collect, PROVIDER, QUERY, PREPARE, EXECUTE, TABLE, DESCRIBE, DISCOVER
from .guard import check
from .release import installed


def profile_path():
    return Path(
        os.environ.get(
            "PROBE_SQLITE",
            Path.home() / ".config/akg/local-dev/private/probe-sqlite.json",
        )
    )


def configuration(path):
    path = Path(path)
    check(
        path.is_file()
        and not path.is_symlink()
        and path.stat().st_mode & 0o077 == 0
        and path.stat().st_size <= 4096
        and path.stat().st_uid == os.getuid(),
        "expected private local configuration",
    )
    config = json.loads(path.read_text())
    check(
        set(config)
        == {
            "schema",
            "source_id",
            "data_environment",
            "driver",
            "allowed_tables",
            "metadata_path",
            "data_path",
        }
        and config["driver"] == "sqlite"
        and config["source_id"] == "local-business-copy"
        and config["data_environment"] == "historical_copy",
        "expected local SQLite profile",
    )
    schema = config.pop("schema")
    names = config["allowed_tables"]
    check(
        isinstance(names, list)
        and 1 <= len(names) <= 12
        and len(set(names)) == len(names)
        and all(
            isinstance(n, str) and re.fullmatch("[A-Z][A-Z_0-9]{0,79}", n)
            for n in [schema, *names]
        ),
        "enumerate the required tables",
    )
    for k in ("metadata_path", "data_path"):
        f = Path(config[k])
        check(
            f.is_absolute()
            and f.is_file()
            and f.resolve() == f
            and f.suffix == ".sqlite",
            "expected local SQLite files",
        )
    check(
        config["metadata_path"] != config["data_path"],
        "expected separate data and metadata",
    )
    return dict(
        config,
        schemas=[schema],
        catalog_schema=schema,
        allowed_tables=[schema + "." + n for n in names],
        timeout_seconds=8,
        request_timeout_seconds=15,
    )


async def direct(name, limit, profile, *, with_catalog=False):
    config = configuration(profile)
    versions = {}
    wheels = {}
    for package in ("epri-catalog-mcp", "epri-query-mcp"):
        wheels[package], files = installed(package, "0.1.2")
        versions[package] = digest(["0.1.2", files])

    from epri_catalog.service import CatalogService
    from epri_query.service import QueryService

    catalog = CatalogService(dict(config, instance_id="akg-local-catalog"))
    query = QueryService(dict(config, instance_id="akg-local-query"))
    methods = {
        PROVIDER + "__describe_service": catalog.describe_service,
        QUERY + "__describe_service": query.describe_service,
        DISCOVER: catalog.discover_business_objects,
        DESCRIBE: catalog.describe_data_table,
        TABLE: query.describe_data_table,
        PREPARE: query.prepare_data_query,
        EXECUTE: query.execute_data_query,
    }

    async def call(operation, params):
        return methods[operation](**params)

    revision = digest(
        dict(
            versions=versions,
            environment=config["data_environment"],
            access="in_process",
            tables=sorted(config["allowed_tables"]),
        )
    )
    sample = await collect(
        call, name, limit, revision, "in_process", with_catalog=with_catalog
    )
    sample.evidence["backends"] = versions
    sample.evidence["wheels"] = wheels
    return sample
