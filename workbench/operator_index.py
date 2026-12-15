"""Read-only index of independently tested operators, scoped to visible draft units."""

from collections import Counter, defaultdict

from akg.knowledge import digest
from . import selector_boundary, selector_template as template


def collect(nodes):
    """Consume only the graph's revision-checked runtime projections.

    A static tool vertex, a published knowledge contract or a repeated JVM
    implementation never constitutes a preview. Keep the observation references
    for each source and release separate, with no implicit "latest" across units.
    """
    matched = defaultdict(list)
    reviewed = {}
    static = contracts = 0
    for node in nodes:
        if node["kind"] == "tool":
            static += bool(node.get("tool", {}).get("lineage"))
            contracts += bool(node.get("contract"))
        if node["kind"] != "unit" or not node.get("draft"):
            continue
        proof = node.get("derived", {})
        review = proof.get("operator_review")
        if not review:
            continue
        deferred = reviewed[node["draft"]] = dict(
            draft=node["draft"],
            title=node["label"],
            entry=proof["entry"],
            reason=review["reason"],
        )
        if review["reason"] != "eligible":
            continue
        if not template.matches(review):
            deferred["reason"] = "outside_template"
            continue
        deferred["reason"] = "missing_receipt"
        for row in proof.get("observations", ()):
            op = row.get("operator")
            if not op or not (
                row["draft"] == node["draft"]
                and row["entry"] == proof["entry"]
                and row["report"] == proof["report"]
                and row["production_verified"] is row["executable"] is False
                and op["authorized"] is False
                and op["name"] == template.NAME
                and op["candidate"] == review["candidate"]
                and op["operator"]
                == review["operator"]
                == digest([template.DEFINITION, template.ROLES])
            ):
                continue
            matched[op["operator"], op["revision"]].append((node, row))

    groups = []
    conflicts = differences = 0
    admitted = set()
    for (identity, release), sources in sorted(matched.items()):
        previews = (row["operator"] for _, row in sources)
        artifacts = {
            (op["candidate"], op["archive"], op["code"].get(template.MODULE))
            for op in previews
        }
        if len(artifacts) != 1:
            conflicts += 1
            for node, _ in sources:
                reviewed[node["draft"]]["reason"] = "release_conflict"
            continue
        if any(
            not row["cases"]
            or any(
                case["status"] != "match" or case["path_matches"] is not True
                for case in row["cases"]
            )
            for _, row in sources
        ):
            differences += 1
            for node, _ in sources:
                reviewed[node["draft"]]["reason"] = "trial_difference"
            continue
        ((candidate, archive, module_sha),) = artifacts
        links = {}
        for node, row in sources:
            key = node["draft"]
            origin = links.setdefault(
                key,
                dict(
                    draft=key,
                    node=node["id"],
                    title=node["label"],
                    entry=row["entry"],
                    report=row["report"],
                    receipts=[],
                ),
            )
            origin["receipts"].append(
                dict(
                    source=row["source"]["kind"],
                    revision=row["revision"],
                    cases=len(row["cases"]),
                    confirmed=row["operator"]["confirmed"],
                    rejected=row["operator"]["rejected"],
                    direct_cases=len(
                        row["operator"].get("backend_check", {}).get("matched_rows", ())
                    ),
                    projection_checked=all(
                        c.get("projection_matches") is True for c in row["cases"]
                    ),
                    collisions=len(row.get("projection_examples", [])),
                )
            )
        admitted.update(links)
        # A public example is available only for the release exercised by this
        # synthetic test batch. Historical inputs are never projected here.
        example = {"module_sha256": module_sha} if module_sha else {}
        if any(row.get("projection_examples") for _, row in sources):
            example["example"] = selector_boundary.example(template.NAME, release)
            if module_sha:
                example["python_example"] = selector_boundary.python_example()
        groups.append(
            dict(
                name=template.NAME,
                definition=template.DEFINITION,
                roles=template.ROLES,
                operator=identity,
                revision=release,
                candidate=candidate,
                archive=archive,
                origins=[links[key] for key in sorted(links)],
                **example,
            )
        )
    deferred = sorted(
        (row for key, row in reviewed.items() if key not in admitted),
        key=lambda row: (row["reason"], row["entry"], row["draft"]),
    )
    return dict(
        schema="akg.operator-review/1",
        static_calls=static,
        contracts=contracts,
        reviewed_units=len(reviewed),
        source_units=len(admitted),
        excluded=dict(Counter(row["reason"] for row in deferred)),
        deferred=deferred,
        operators=len({g["operator"] for g in groups}),
        revisions=len(groups),
        conflicts=conflicts,
        differences=differences,
        groups=groups,
        executable=False,
        published=False,
    )
