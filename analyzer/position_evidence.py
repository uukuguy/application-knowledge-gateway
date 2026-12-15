"""Replay a synthetic equality trial. Only the bounded conclusion can enter masked inference."""

from workbench.catalog_review import HEX, validate
from .contextual import digest, project_catalog, hits
from .field_alignment import Reference, Window, align
from .reader_usage import usage
from .runtime_evidence import group, integer

SCHEMA = "akg.synthetic-reader-trial/1"
LEGEND = (
    "synthetic_positions 来自同一合成取数方法的两批行。只把条件列、输出列与可见目录字段做候选对应。"
    "按条件列与参数 0 相等筛选，按原顺序输出标识，保留重复项。输出拼接只用于展示。"
    "必须保留列序待核，不推断现场单位、业务日、量测性质或取数权限。"
    "若与其他线索冲突请弃答。此依据只适用于本入口，不能外推到共享取数的其他方法。"
)


def require(ok):
    if not ok:
        raise ValueError("invalid synthetic reader evidence")


def projection(raw, tables):
    catalog = project_catalog(raw)
    require(isinstance(tables, list) and 2 <= len(tables) <= 8)
    objects = []
    for item in tables:
        require(set(item) == {"term", "fields", "primary"})
        term = item["term"]
        require(term in catalog and integer(item["primary"], 1))
        labels = catalog[term]["fields"]
        fields = item["fields"]
        require(
            isinstance(fields, list)
            and len(fields) == 2
            and all(integer(i, len(labels) - 1) for i in fields)
            and len(set(fields)) == 2
            and len(set(labels)) == len(labels)
        )
        columns = [
            dict(
                ref=digest([term, labels[i]]),
                label=labels[i],
                primary=j == item["primary"],
                reference="none",
                type="other",
            )
            for j, i in enumerate(fields)
        ]
        objects.append(
            dict(
                id=term, label=catalog[term]["label"], ref=digest(term), columns=columns
            )
        )
    result = dict(
        schema="akg.catalog-projection/1",
        provider="fixture",
        origin="synthetic",
        source=digest(SCHEMA),
        snapshot=digest(tables),
        contract=digest(raw),
        objects=objects,
    )
    validate(result)
    return result


def window(profile, shape, snapshot, batch, groups):
    require(set(batch) == {"observed", "references", "checks"})

    def token(value):
        group(groups, value)
        return str(value)

    def rows(values):
        require(isinstance(values, list) and 2 <= len(values) <= 32)
        result = []
        for pair in values:
            require(isinstance(pair, list) and len(pair) == 2)
            result.append(tuple(token(x) for x in pair))
        return tuple(result)

    observed = rows(batch["observed"])
    require(
        isinstance(batch["references"], list)
        and len(batch["references"]) == len(snapshot["objects"])
    )
    refs = tuple(
        Reference(
            obj["ref"],
            tuple((col["ref"], "raw") for col in obj["columns"]),
            rows(items),
        )
        for obj, items in zip(snapshot["objects"], batch["references"], strict=True)
    )
    checks = batch["checks"]
    require(isinstance(checks, list) and 2 <= len(checks) <= 16)
    seen = set()
    matched = empty = False
    for case in checks:
        require(
            set(case) == {"input", "outputs"}
            and isinstance(case["outputs"], list)
            and len(case["outputs"]) <= 32
        )
        value = token(case["input"])
        require(value not in seen)
        seen.add(value)
        actual = [token(x) for x in case["outputs"]]
        expected = [
            r[shape["projection"]] for r in observed if r[shape["condition"]] == value
        ]
        require(actual == expected)
        matched |= bool(actual)
        empty |= not actual
    require(matched and empty and {r[shape["condition"]] for r in observed} <= seen)
    return Window(profile["report"], shape["reader"], digest(snapshot), observed, refs)


def evaluate(report, raw, proof, sha):
    require(
        set(proof)
        == {
            "schema",
            "source",
            "report",
            "package",
            "reader",
            "catalog",
            "observer",
            "tables",
            "batches",
            "executable",
            "production_verified",
        }
        and proof["schema"] == SCHEMA
        and proof["source"] == "synthetic"
        and proof["executable"] is proof["production_verified"] is False
        and digest(proof) == sha
        and HEX.fullmatch(proof["observer"])
        and proof["catalog"] == digest(raw)
        and proof["report"] == digest(report)
        and proof["package"] == report["package_sha256"]
        and isinstance(proof["batches"], list)
        and len(proof["batches"]) == 2
    )
    profile = usage(report)
    choices = [
        s
        for s in profile["selector_shapes"]
        if s["reader"] == proof["reader"]
        and s["predicate"] == "eq"
        and {s["condition"], s["projection"]} == {0, 1}
    ]
    require(len(choices) == 1)
    (shape,) = choices
    snapshot = projection(raw, proof["tables"])
    # First-seen group numbers preserve equality only. The observer checks
    # the JVM result for each criterion, including empty outputs.
    groups = set()
    fit, held = [window(profile, shape, snapshot, b, groups) for b in proof["batches"]]
    result = align(profile, snapshot, fit, held)
    require(result["status"] == "sample_candidate" and shape in result["selectors"])
    bindings = {b["position"]: b for b in result["bindings"]}
    condition = bindings[shape["condition"]]
    output = bindings[shape["projection"]]
    require(
        output["primary"]
        and not condition["primary"]
        and condition["object"] == output["object"]
    )
    return shape, dict(
        term=output["object"],
        path=shape["path"],
        predicate=shape["predicate"],
        condition=dict(position=shape["condition"], field=condition["label"]),
        projection=dict(position=shape["projection"], field=output["label"]),
        batches=result["observed_rows"],
        checks=sum(len(b["checks"]) for b in proof["batches"]),
        alternatives=result["marginal_matches"],
        field_identity_verified=False,
    )


def attach(report, raw, data, proof, sha, masked):
    """No application names, per-row groups, identifiers or backend controls go to the model."""
    require(masked is True)
    shape, summary = evaluate(report, raw, proof, sha)
    (i,) = [
        i for i, unit in enumerate(report["units"]) if unit["entry"] == shape["entry"]
    ]
    candidate = data["candidates"][i]
    require(candidate["id"] == i and set(shape["path"]) <= set(candidate["site_ids"]))
    previous = hits(data, candidate, project_catalog(raw))
    require(not previous or set(previous) == {summary["term"]})
    candidate["synthetic_positions"] = summary
    # Pin the private trial in the stage log, outside the model request.
    data["position_sha256"] = sha
