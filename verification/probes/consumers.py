"""Check that the supplied-row selector stops before application-specific rendering."""

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from akg.knowledge import digest
from analyzer.distill import screen
from workbench import selector_boundary as boundary
from . import client, operator_build
from .fixture import Fixture, ENTRIES, check
from .observe import run
from .selection import select


def observe(env, name, protocol, operator):
    selected = operator_build.check_candidate(env)
    check(selected["operator"] == operator, "renderer changed the selection")
    traces, projected, rendered, counts = [], [], [], []
    detected = 0
    for index, (args, ids) in enumerate(protocol):
        check(select(**args) == ids, "unexpected selector result")
        payload = ";".join(f"{r['line_id']},{r['voltage_kv']}" for r in args["lines"])

        def probe(expected):
            return run(
                env,
                "circuits",
                {"lines": payload},
                (args["voltage_kv"],),
                synthetic=True,
                projection=expected,
            )

        trial = probe(ids)
        text = trial["synthetic_result"]
        check(
            trial["status"] == "match"
            and trial["path_matches"] is trial["projection_matches"] is True
            and trial["result_rows"] == len(ids)
            and text == boundary.SEPARATORS[name].join(ids),
            "wrong selection or rendering",
        )
        traces.append(digest(trial))
        projected.append(ids)
        rendered.append(text)
        counts.append(trial["result_rows"])
        if name == "colon" and index in boundary.COLLISIONS:
            wrong = protocol[(index + 1) % len(boundary.COLLISIONS)][1]
            control = probe(wrong)
            check(
                ids != wrong
                and ":".join(wrong) == text
                and control["synthetic_result"] == text
                and control["original_matches"] is control["observed_matches"] is True
                and control["path_matches"] is True
                and control["projection_matches"] is False
                and control["status"] == "different",
                "equal text concealed a different projection",
            )
            detected += 1
            traces.append(digest(control))
    return dict(
        report=env.revision,
        candidate=selected["revision"],
        rows=counts,
        projected=digest(projected),
        rendered=digest(rendered),
        witness=digest(traces),
        detected=detected,
    )


async def experiment(base, archive, preview):
    protocol = boundary.public_cases()
    operator = preview["proof"]["operator"]
    views = {"comma": observe(base, "comma", protocol, operator)}
    for name in ("colon", "semicolon", "unknown"):
        with TemporaryDirectory() as tmp:
            env = Fixture(Path(tmp), renderer=name).for_version(6)
            if name == "unknown":
                result = screen(env.report, env.catalog, env.inputs)
                (missing,) = [
                    row
                    for row in result["unselected"]
                    if row["entry"] == ENTRIES["circuits"]
                ]
                check(
                    not result["template"]["matches"]
                    and missing["reason"] == "unresolved_return",
                    "unknown renderer admitted",
                )
                unsupported = dict(report=env.revision, reason=missing["reason"])
            else:
                views[name] = observe(env, name, protocol, operator)
    invocation = await client.verify(archive, preview, protocol)
    return dict(
        schema=boundary.SCHEMA,
        observer=base.instrumentation,
        operator=operator,
        variants=views,
        unsupported=unsupported,
        mcp=invocation,
        production_verified=False,
        executable=False,
    )


def main():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        base = Fixture(root).for_version(6)
        archive = root / "selector.pyz"
        preview = operator_build.package(base, archive)
        result = asyncio.run(experiment(base, archive, preview))
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
