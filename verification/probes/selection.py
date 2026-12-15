"""Contract and request adapter for the independently importable selector."""

from hashlib import sha256
import json

if __package__:
    from . import akg_line_selector as core
else:  # Top-level import from the isolated stdio zipapp.
    import akg_line_selector as core

select = core.select_line_ids_by_voltage
NAME = "select_line_ids_by_voltage"
BOUND = core.MAX_ROWS
VOLTAGE = {"type": "integer", "minimum": core.MIN_KV, "maximum": core.MAX_KV}
IDENTIFIER = {
    "type": "string",
    "minLength": 1,
    "maxLength": core.MAX_ID_LENGTH,
    "pattern": core.ID_PATTERN,
}


def content_id(item):
    return sha256(
        json.dumps(
            item,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode()
    ).hexdigest()


def shape(**fields):
    return dict(
        type="object",
        properties=fields,
        required=list(fields),
        additionalProperties=False,
    )


def contract(revision):
    return dict(
        name=NAME,
        description="隔离验证用。按整数千伏值等值筛选已提供的线路，保留输入顺序和重复项。不能传入电压编码。无取数、发布或现场签认能力。",
        inputSchema=shape(
            expected_revision=dict(type="string", const=revision),
            lines=dict(
                type="array",
                maxItems=BOUND,
                items=shape(line_id=IDENTIFIER, voltage_kv=VOLTAGE),
            ),
            voltage_kv=VOLTAGE,
        ),
        outputSchema=shape(
            line_ids=dict(type="array", maxItems=BOUND, items=IDENTIFIER),
            count=dict(type="integer", minimum=0, maximum=BOUND),
            revision=dict(type="string", const=revision),
            production_authorized=dict(const=False),
        ),
        annotations=dict(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )


def dispatch(name, arguments, revision):
    if (
        name != NAME
        or not isinstance(arguments, dict)
        or set(arguments) != {"lines", "voltage_kv", "expected_revision"}
    ):
        raise ValueError("unsupported operation or arguments")
    if arguments["expected_revision"] != revision:
        raise ValueError("stale operator revision")
    ids = select(arguments["lines"], arguments["voltage_kv"])
    return dict(
        line_ids=ids, count=len(ids), revision=revision, production_authorized=False
    )
