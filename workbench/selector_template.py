"""Selected synthetic MCP template. Also packaged verbatim for offline validation."""

NAME = "select_line_ids_by_voltage"
SCHEMA = "akg.operator-preview/4"
MODULE = "akg_line_selector.py"
FILES = ("__main__.py", "selection.py", "selector_template.py", MODULE)
DEFINITION = {
    "kind": "filter_project_integer",
    "object": "line",
    "input": {"quantity": "voltage", "unit": "kV", "type": "int32"},
    "operation": "eq",
    "output": {"type": "text", "domain": "equipment"},
    "ordered": True,
    "duplicates": "preserve",
}
ROLES = {
    "condition": {"term": "line", "code": "GOAS.VOLTAGE", "field": "电压等级"},
    "projection": {"term": "line", "code": "GOAS.LINE_ID", "field": "标识"},
}


def matches(candidate):
    # A compatible type and unit alone cannot select a business metric.
    return candidate["definition"] == DEFINITION and candidate["roles"] == ROLES
