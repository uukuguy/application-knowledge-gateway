"""Recover cross-artifact call sites from a bound scan, without loading classes."""

from collections import defaultdict


def owner(method):
    return method.partition(":")[0].rpartition(".")[0]


def sites(report):
    """Index distinct bytecode sites. Prefer anchor evidence over repeated IR traces."""
    found = {}

    def record(caller, callee, offset, basis):
        if caller and callee and type(offset) is int and offset >= 0:
            found.setdefault((caller, offset, callee), basis)

    for call in report.get("calls", ()):
        record(call["caller"], call["callee"], call["offset"], "锚点路径")
    for source in report.get("operand_sources", ()):
        for key in ("x", "y"):
            arg = source.get(key) or {}
            record(source["method"], arg.get("helper"), arg.get("invoke"), "操作数来源")
    for method, result in report.get("returns", {}).items():
        stack = [result.get("root")]
        while stack:
            node = stack.pop()
            if not node:
                continue
            if node.get("op") == "static_call":
                record(method, node.get("callee"), node.get("offset"), "返回表达式")
            stack.extend(node.get("children", ()))
    return found


def sources(report, unit, indexed):
    artifacts = {a["id"]: a for a in report.get("artifacts", ())}

    def artifact(method):
        cls = report.get("classes", {}).get(owner(method)) or {}
        return artifacts.get(cls.get("artifact"))

    entry = unit["entry"]
    methods = set(unit["logic_methods"])
    roles = defaultdict(lambda: defaultdict(set))
    cross = []
    calls = []
    data = set(unit["readers"])
    for (caller, offset, callee), basis in indexed.items():
        if callee != entry and not (caller in methods and callee in methods):
            continue
        calls.append((caller, callee, basis))
        a, b = artifact(caller), artifact(callee)
        if a and b and a["sha256"] != b["sha256"]:
            cross.append(
                (a, b, dict(caller=caller, callee=callee, offset=offset, basis=basis))
            )

    # Reverse reachability from readers, stopping at the unit boundary.
    while True:
        parents = {a for a, b, _ in calls if b in data and b != entry}
        if parents <= data:
            break
        data.update(parents)

    def mark(method, role):
        if a := artifact(method):
            roles[a["id"]][role].add(method)

    if artifact(entry) and report.get("returns", {}).get(entry, {}).get("root"):
        mark(entry, "主实现候选")
        for caller, callee, basis in calls:
            if (
                not artifact(caller)
                or not artifact(callee)
                or artifact(caller) == artifact(callee)
            ):
                continue
            if callee == entry and caller not in methods:
                mark(caller, "调用入口")
            elif callee != entry:
                if callee in data:
                    mark(callee, "数据依赖")
                elif basis != "锚点路径":
                    mark(callee, "计算依赖")
    return [
        (artifacts[i], {k: sorted(v) for k, v in by_role.items()})
        for i, by_role in roles.items()
    ], cross


def resolve(report, unit, assessment):
    """Resolve one masked boundary to the actual return site, never by its label."""
    entry = unit["entry"]
    root = report.get("returns", {}).get(entry, {}).get("root") or {}
    children = root.get("children", [])
    if root.get("op") != "return_value" or len(children) != 1:
        return None, "返回表达式未定位"
    result = children[0]
    call = assessment["call"]
    method = entry
    if call is not None:
        stack = [result]
        matches = []
        while stack:
            node = stack.pop()
            if (
                node.get("op") in ("static_call", "callback")
                and node.get("offset") == call
            ):
                matches.append(node.get("callee"))
            stack.extend(node.get("children", []))
        if (
            len(matches) != 1
            or not matches[0]
            or matches[0] not in unit["logic_methods"]
        ):
            return None, "辅助调用位置缺失或有歧义"
        method = matches[0]
        if not report["returns"].get(method, {}).get("root"):
            return None, "辅助方法缺少返回表达式"
    cls = report.get("classes", {}).get(owner(method)) or {}
    artifacts = [a for a in report["artifacts"] if a["id"] == cls.get("artifact")]
    if len(artifacts) != 1:
        return None, "实现制品缺失或有歧义"
    return dict(
        method=method,
        artifact=artifacts[0],
        delegated=call is not None
        and result.get("op") == "static_call"
        and result.get("offset") == call,
    ), ""
