"""Data Gateway registration v1. Only the knowledge projection ships in 0.1."""

from .knowledge import card


def describe_application_knowledge(unit, expected_revision=None):
    try:
        payload = card(unit, expected_revision)
    except ValueError as error:
        return {
            "status": "error",
            "data": {"executable": False},
            "gaps": [{"reason": str(error)}],
        }
    return {"status": "ok", "data": payload, "gaps": []}


def registration():
    revision = card()["revision"]
    return {
        "contract_version": 1,
        "implementation": {"factory": "akg.provider:bind"},
        "id": "application_knowledge",
        "registration_id": "akg:knowledge",
        "title": "应用业务知识",
        "description": "按业务单元解释来源、已知事实和待核条件。仅供检索。",
        "provider": "Application Knowledge Gateway",
        "version": "0.1.0",
        "metadata": {"provider_id": "akg"},
        "tools": [
            {
                "name": "describe_application_knowledge",
                "description": f"S07 获取省间通道。仅提供候选、歧义和证据要求，不输出有效清单。知识修订 {revision}",
                "annotations": {
                    "readOnlyHint": True,
                    "destructiveHint": False,
                    "openWorldHint": False,
                },
                "environment_required": False,
                "execution": {
                    "kind": "local",
                    "target": "akg.provider:describe_application_knowledge",
                },
                "input_schema": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["unit"],
                    "properties": {
                        "unit": {"const": "S07", "type": "string"},
                        "expected_revision": {
                            "type": "string",
                            "pattern": "^[0-9a-f]{64}$",
                        },
                    },
                },
                "output_schema": {
                    "type": "object",
                    "required": ["status", "data", "gaps"],
                    "properties": {
                        "status": {"enum": ["ok", "error"]},
                        "gaps": {"type": "array"},
                        "data": {
                            "type": "object",
                            "required": ["executable"],
                            "properties": {"executable": {"const": False}},
                        },
                    },
                },
            }
        ],
    }


def bind(_host, document):
    """Refuse a stale registration when the installed knowledge changes."""
    expected = registration()
    if any(document.get(k) != v for k, v in expected.items()):
        raise ValueError("AKG knowledge registration does not match installed version")
    target = expected["tools"][0]["execution"]["target"]
    return {target: describe_application_knowledge}
