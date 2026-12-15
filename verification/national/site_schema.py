"""Generation constraints for the intranet endpoint. AKG still validates every answer."""

from analyzer.discovery_review import GRADES, AXES


def object_spec(**fields):
    return dict(
        type="object",
        properties=fields,
        required=list(fields),
        additionalProperties=False,
    )


def choice(values):
    return dict(type="string", enum=sorted(values))


def response_format(name, request):
    text = dict(type="string")
    identifier = dict(type="integer", enum=[x["id"] for x in request["items"]])
    if name in ("static", "supplement"):
        row = object_spec(
            id=identifier,
            grade=choice(GRADES),
            axes=dict(type="array", items=choice(AXES), minItems=6, maxItems=6),
            role=choice(["support", "review", "unit"]),
            hypothesis=text,
            basis=text,
            gap=text,
            operator=dict(anyOf=[text, dict(type="null")]),
        )
    elif name == "pairs":
        row = object_spec(
            id=identifier,
            decision=choice(["duplicate", "distinct", "review"]),
            basis=text,
        )
    elif name in ("boundaries", "adjudication"):
        row = object_spec(
            id=identifier,
            kind=choice(["rule", "composite", "support", "review"]),
            name=text,
            inputs=text,
            output=text,
            basis=text,
            gap=text,
        )
    else:
        raise ValueError("unexpected pass")
    n = len(request["items"])
    schema = object_spec(items=dict(type="array", items=row, minItems=n, maxItems=n))
    return dict(
        type="json_schema",
        json_schema=dict(name="akg_" + name, strict=True, schema=schema),
    )
