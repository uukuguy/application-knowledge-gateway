"""One opt-in operator after an independent JVM comparison. No entry-point wrapping."""

from copy import copy, deepcopy
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from akg.knowledge import digest
from analyzer.distill import screen
from workbench import selector_template as template
from workbench.recovery import walk
from .fixture import ENTRIES, check
from .observe import run
from .selection import NAME, select, contract

HERE = Path(__file__).parent
CASES = [
    ("A,500;B,110;A,220", 500),
    ("Z,220;B,110;Z,220;A,220", 220),
    ("X,110;X,220", 110),
    ("A,110;B,500", 330),
    ("", 500),
    ("T,2147483647;L,-2147483648", -2147483648),
    ("T,2147483647;L,-2147483648", 2147483647),
    ("中,0;北,0", 0),
]


def as_records(payload):
    if not payload:
        return []
    return [
        dict(line_id=k, voltage_kv=int(v))
        for k, v in (r.split(",") for r in payload.split(";"))
    ]


def check_candidate(fixture):
    result = screen(fixture.report, fixture.catalog, fixture.inputs)
    choices = [c for c in result["candidates"] if template.matches(c)]
    check(len(choices) == 1, "no unique bound voltage selector")
    candidate = choices[0]
    check(
        NAME == template.NAME
        and candidate["operator"] == digest([template.DEFINITION, template.ROLES])
        and candidate["evidence"]["entry"] == ENTRIES["circuits"],
        "fixture driver does not match discovered candidate",
    )
    return candidate


def collision(fixture):
    """The same ID can mask using the wrong source row. Flip only the IR condition."""
    changed = deepcopy(fixture.located)
    comparisons = [
        node
        for unit in changed["units"]
        if unit["logic"]["entry"] == ENTRIES["circuits"]
        for c in unit["logic"]["clauses"]
        if c["kind"] == "helper"
        for _, node in walk(c["value"])
        if node["op"] == "eq"
    ]
    check(len(comparisons) == 1, "unexpected condition count")
    comparisons[0]["op"] = "ne"
    altered = copy(fixture)
    altered.located = changed
    result = run(altered, "circuits", {"lines": "X,110;X,220"}, (110,), synthetic=True)
    return (
        result["original_matches"]
        and result["observed_matches"]
        and result["path_matches"] is False
        and result["status"] == "different"
    )


def qualify(fixture):
    candidate = check_candidate(fixture)
    receives = []
    for payload, kv in CASES:
        records = as_records(payload)
        ids = select(records, kv)
        observation = run(
            fixture,
            "circuits",
            {"lines": payload},
            (kv,),
            synthetic=True,
            projection=ids,
        )
        # The v3 witness already includes the typed IDs and the complete
        # program result. Require their element-wise comparison before hashing.
        check(
            observation.pop("projection_matches") is True
            and observation["status"] == "match",
            "operator result mismatch",
        )
        counts = {c["role"]: c["calls"] for c in observation["callbacks"]}
        check(
            counts == dict(filter=len(records), map=len(ids)), "callback count mismatch"
        )
        receives.append(digest([payload, kv, observation, ids]))
    check(collision(fixture), "did not detect wrong matching row")
    return candidate, dict(
        cases=len(receives), witness=digest(receives), counterexample_detected=True
    )


def package(fixture, out):
    candidate, validation = qualify(fixture)
    files = {
        "__main__.py": (HERE / "server.py").read_bytes(),
        "selection.py": (HERE / "selection.py").read_bytes(),
        template.MODULE: (HERE / template.MODULE).read_bytes(),
        "selector_template.py": Path(template.__file__).read_bytes(),
    }
    info = dict(
        schema=template.SCHEMA,
        roles=candidate["roles"],
        definition=candidate["definition"],
        operator=candidate["operator"],
        candidate=candidate["revision"],
        report=fixture.revision,
        instrumentation=fixture.instrumentation,
        code={n: sha256(b).hexdigest() for n, b in files.items()},
        validation=validation,
        authorized=False,
    )
    revision = digest(info)
    files["preview.json"] = json.dumps(
        dict(info, revision=revision), sort_keys=True, ensure_ascii=False
    ).encode()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("xb") as write:
        with ZipFile(write, "w") as archive:
            for name, content in sorted(files.items()):
                archive.writestr(ZipInfo(name), content)
    return dict(
        archive=sha256(out.read_bytes()).hexdigest(),
        revision=revision,
        proof=info,
        contract=contract(revision),
    )
