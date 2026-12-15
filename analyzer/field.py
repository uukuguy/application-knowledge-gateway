"""Portable field collector. Only JVM metadata exits the scan."""

import argparse
import re
from . import facts, returns, queries, iterables, pipelines, states, ordered_rows
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from zipfile import BadZipFile

from .inventory import inventory

SCHEMA = "akg.field/1"
FIELDS = ("artifacts", "classes", "methods", "sites", "gaps")


def encode(data):
    return json.dumps(
        data, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode()


def collect(
    app,
    deps,
    enhanced=False,
    keys=(),
    logic=False,
    query_policy=None,
    collections=False,
    functions=False,
    codes=None,
    loops=False,
):
    projections = {} if loops else None
    if loops and codes is None:
        codes = []
    state_scan = states.Scan(codes) if codes is not None else None
    functions = functions or state_scan is not None
    functional = dict(sites=[], patterns={}) if functions else None
    collections = collections or functions
    query_scan = queries.QueryScan(query_policy) if query_policy is not None else None
    logic = logic or query_scan is not None or collections
    patterns = {} if collections else None
    enhanced = enhanced or logic
    slices = {} if logic else None
    observations = {} if enhanced else None
    payload = dict(
        zip(
            FIELDS,
            inventory(
                [app, *deps],
                observations,
                keys,
                slices,
                query_scan,
                patterns,
                functional,
                state_scan,
                projections,
            ),
            strict=True,
        )
    )
    payload.update(schema=SCHEMA, executable=False)
    if enhanced:
        facts.validate(observations, payload["methods"], payload["sites"])
        payload.update(schema="akg.field/2", facts=observations)
    if logic:
        returns.validate(slices, payload["methods"], payload["sites"], observations)
        payload.update(schema="akg.field/3", returns=slices)
    if query_scan is not None:
        evidence = query_scan.report(payload["sites"])
        queries.validate(evidence, payload["sites"], slices)
        payload.update(schema="akg.field/4", queries=evidence)
    if collections:
        iterables.validate(
            patterns, payload["methods"], payload["sites"], observations, slices
        )
        payload.update(schema="akg.field/5", collections=patterns)
    if functional is not None:
        pipelines.validate(
            functional,
            payload["methods"],
            payload["sites"],
            payload["gaps"],
            observations,
            slices,
        )
        payload.update(schema="akg.field/6", functions=functional)
    if state_scan is not None:
        states.validate(
            state_scan.payload,
            payload["methods"],
            payload["sites"],
            observations,
            slices,
        )
        payload.update(schema="akg.field/7", states=state_scan.payload)
    if projections is not None:
        ordered_rows.validate(
            projections, payload["methods"], payload["sites"], observations, slices
        )
        payload.update(schema="akg.field/8", ordered_rows=projections)
    return encode(dict(payload=payload, sha256=sha256(encode(payload)).hexdigest()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("application", type=Path)
    parser.add_argument("--dep", type=Path, action="append", default=[])
    parser.add_argument(
        "--states", action="store_true", help="bounded status branches and --functions"
    )
    parser.add_argument(
        "--allow-codes",
        type=Path,
        help="ordered list of approved state tokens, one per line, implies --states",
    )
    parser.add_argument(
        "--functions",
        action="store_true",
        help="include bounded static lambda linkage and consumers, implies --collections",
    )
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument(
        "--facts", action="store_true", help="include numeric and control-flow evidence"
    )
    parser.add_argument(
        "--logic",
        action="store_true",
        help="include bounded return expressions and --facts",
    )
    parser.add_argument(
        "--collections",
        action="store_true",
        help="include bounded collection filters and --logic",
    )
    parser.add_argument(
        "--allow-keys", type=Path, help="approved exact string arguments, one per line"
    )
    parser.add_argument(
        "--query-policy",
        type=Path,
        help="approved SELECT ports, tables and fields; includes --logic",
    )
    parser.add_argument(
        "--ordered-rows",
        action="store_true",
        help="include verified integer filter loops returning ordered lists and --states",
    )
    args = parser.parse_args()
    try:
        keys = (
            set(args.allow_keys.read_text().splitlines()) if args.allow_keys else set()
        )
        if args.allow_keys and (
            not (
                args.facts
                or args.logic
                or args.query_policy
                or args.collections
                or args.functions
                or args.states
                or args.ordered_rows
                or args.allow_codes
            )
            or not all(re.fullmatch(facts.KEY, k) for k in keys)
        ):
            parser.error("approved identifiers require --facts or --logic")
        policy = None
        if args.query_policy:
            with args.query_policy.open("rb") as stream:
                raw = stream.read((1 << 20) + 1)
            if len(raw) > 1 << 20:
                parser.error("query policy exceeds 1 MiB")
            policy = json.loads(raw)
            if not isinstance(policy, dict):
                parser.error("expected a query policy")
        codes = [] if args.states else None
        if args.allow_codes:
            with args.allow_codes.open("rb") as stream:
                raw = stream.read(8193)
            if len(raw) > 8192 or not raw:
                parser.error("expected an approved code list within 8 KiB")
            codes = raw.decode("ascii").splitlines()
        content = collect(
            args.application,
            args.dep,
            args.facts,
            keys,
            args.logic,
            policy,
            args.collections,
            args.functions,
            codes,
            args.ordered_rows,
        )
        if len(content) > 64 << 20:
            raise ValueError("Transfer exceeds 64 MiB, narrow explicit dependencies")
        with args.output.open("xb") as stream:
            stream.write(content)
        print("SHA-256", sha256(content).hexdigest())
    except (OSError, ValueError, subprocess.SubprocessError, BadZipFile) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
