"""Only the public synthetic fixture may be sent to the selected local-dev model."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import json
from collections import Counter
from copy import deepcopy

from analyzer import discovery_review as review, semantic
from analyzer.field import encode
from akg.knowledge import digest
from workbench.settings import Settings
from .fixture import Fixture
from .guard import check


def contrasts(request):
    rows = [x["evidence"] for x in request["items"]]
    cases = []
    for a, b in [(0, 6), (2, 2), (4, 5), (8, 8), (6, 7), (0, 0)]:
        cases.append((rows[a], rows[b], "duplicate" if a == b else "distinct"))
    for i, old, new in [(2, " = ", " ≥ "), (1, " < ", " ≤ "), (5, " ≥ ", " > ")]:
        alt = deepcopy(rows[i])
        formula = alt["helper_results" if i != 5 else "formulas"][0]
        check(formula["formula"].count(old) == 1, "unexpected fixture expression")
        formula["formula"] = formula["formula"].replace(old, new)
        cases.append((alt, rows[i], "distinct"))
    return dict(
        items=[dict(id=i, left=a, right=b) for i, (a, b, _) in enumerate(cases)]
    ), [k for _, _, k in cases]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    out = args.out.resolve()
    if out.is_relative_to(Path(__file__).resolve().parents[2]) or args.out.is_symlink():
        parser.error("use a private directory outside the repository")
    if not args.replay:
        out.mkdir(mode=0o700, parents=True)
        root = Path(os.environ.get("AKG_DIR", Path.home() / ".config/akg/local-dev"))
        cfg = Settings("local-dev", root / "private", root / "state", os.environ)
        model = cfg.models[cfg.selection["llm"]]
    with TemporaryDirectory() as tmp:
        env = Fixture(Path(tmp))
        plain = review.packet(env.report, env.catalog)
        typed = review.packet(env.report, env.catalog, env.inputs)
        pairs, expected = contrasts(plain)
        versions = set()
        for name, request in [("catalog", plain), ("typed", typed), ("pairs", pairs)]:
            prompt = review.PAIR if name == "pairs" else review.PROMPT
            ref = digest([env.revision, request, prompt])
            path = out / (name + ".json")
            if args.replay:
                audit = json.loads(path.read_bytes())
                check(
                    ref == audit["request"]
                    and digest(audit["response"]) == audit["response_sha"],
                    "changed audit",
                )
            else:
                result, actual = semantic.complete(model, request, system_prompt=prompt)
                audit = dict(
                    request=ref,
                    response=result,
                    response_sha=digest(result),
                    model=actual,
                    profile=model["profile_revision"],
                )
                path.write_bytes(encode(audit))
            versions.add((audit["profile"], audit["model"]))
            check(len(versions) == 1, "model changed")
            rows = review.validate(request, audit["response"], pairs=name == "pairs")
            print(name, digest(audit)[:12], audit["model"], flush=True)
            if name == "pairs":
                print(
                    Counter(
                        (label, r["decision"])
                        for label, r in zip(expected, rows, strict=True)
                    )
                )
            else:
                print(
                    Counter(x["grade"] for x in rows),
                    Counter(x["role"] for x in rows),
                    sum(bool(x["operator"]) for x in rows),
                    flush=True,
                )


if __name__ == "__main__":
    main()
