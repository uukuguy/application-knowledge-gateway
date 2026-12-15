"""Check ordered intermediate observations against the same unit's local return trees."""

from .recovery import walk

KINDS = {"pipeline", "merge", "fold"}


def sites(report, unit):
    """Map each supported operation to its own input path, excluding parent prefixes."""
    result = {}
    for method in unit["evidence_methods"]:
        root = report["returns"].get(method, {}).get("root")
        if not root:
            continue
        for _, n in walk(root):
            op = n["op"]
            if op in ("map_rows", "filter_rows"):
                if any(
                    s["caller"] == method
                    and s["status"] == "consumed"
                    and s["role"] == op.removesuffix("_rows")
                    and s["consumer"] == n["offset"]
                    and s["offset"] == n["children"][1]["offset"]
                    for s in report["functions"]["sites"]
                ):
                    result[method, n["offset"], "pipeline"] = None
            elif op == "group_sorted":
                if path := n["children"][0].get("path"):
                    result[method, n["offset"], "merge"] = path
            elif op in ("fold_add", "fold_subtract"):
                paths = [
                    b["x"]["path"]
                    for b in report.get("operand_sources", [])
                    if b["method"] == method
                ]
                if len(paths) == 1:
                    result[method, n["offset"], "fold"] = paths[0]
    return result


def valid(allowed, events, reads, returned, *, complete=False):
    """Only complete iterations have one comparable step per supplied row."""
    seen = set()
    for method, offset, kind, count in events:
        key = method, offset, kind
        if (
            type(offset) is not int
            or key not in allowed
            or key in seen
            or type(count) is not int
            or not 1 <= count <= 50000
        ):
            return False
        path = allowed[key]
        if path is None:
            if count != 1:
                return False
        else:
            rows = sum(n for p, n in reads if p[-len(path) :] == path)
            if not rows or count > rows or (returned and count != rows):
                return False
        seen.add(key)
    if complete and returned:
        for key, path in allowed.items():
            if key in seen:
                continue
            if path is None or any(n > 0 and p[-len(path) :] == path for p, n in reads):
                return False
    return True
