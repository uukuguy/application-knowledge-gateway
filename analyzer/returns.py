"""Bounded JVM value slices. Only typed nodes and bytecode offsets leave the site."""

import re

from .facts import INVERSE, number
from . import columns

# These replacements require the entire descriptor, including the return type.
LIBRARY = {
    "java/lang/String.isEmpty:()Z": "is_empty",
    "java/util/Set.isEmpty:()Z": "is_empty",
    "java/util/List.isEmpty:()Z": "is_empty",
    "java/util/Map.isEmpty:()Z": "is_empty",
    "java/util/Collection.isEmpty:()Z": "is_empty",
    "java/lang/String.split:(Ljava/lang/String;I)[Ljava/lang/String;": "split",
    "java/lang/String.split:(Ljava/lang/String;)[Ljava/lang/String;": "split",
    "java/lang/Integer.parseInt:(Ljava/lang/String;)I": "parse_int",
    "java/lang/Integer.intValue:()I": "unbox_int",
    "java/lang/Math.abs:(I)I": "abs",
}
ARITY = {
    **dict.fromkeys(
        (
            "this",
            "parameter",
            "literal",
            "null",
            "opaque_string",
            "comma",
            "semicolon",
            "static_field",
        ),
        0,
    ),
    **dict.fromkeys(
        (
            "field",
            "cast",
            "return_value",
            "negate",
            "is_null",
            "not_null",
            "is_empty",
            "parse_int",
            "unbox_int",
            "abs",
        ),
        1,
    ),
    **dict.fromkeys(("add", "subtract", "multiply", "array_index", *INVERSE), 2),
    "choose": 3,
}
INVOKE = {"call", "static_call", *LIBRARY.values()}
GAPS = {
    "unsupported",
    "cycle",
    "exception_handler",
    "budget",
    "control_flow",
    "unresolved_call",
    "no_code",
    "stack",
}
MAX_NODES = 192
MAX_DEPTH = 26
MAX_STEPS = 512
MAX_ARGS = 16
ARG = re.compile(r"\[*(?:[BCDFIJSZ]|L[\w$/]+;)")


def parameters(signature):
    return ARG.findall(signature.split("(", 1)[1].split(")", 1)[0])


def node(op, pos, *children, value=None):
    return dict(
        op=op,
        offset=pos,
        **({"value": value} if value is not None else {}),
        **({"children": list(children)} if children else {}),
    )


def walk(root):
    """Bound the expanded size even for expressions sharing the same local value."""
    todo = [(root, 1)]
    count = 0
    while todo:
        item, depth = todo.pop()
        count += 1
        if depth > MAX_DEPTH or count > MAX_NODES:
            raise ValueError("return expression budget")
        yield item
        todo.extend((child, depth + 1) for child in reversed(item.get("children", [])))


def choose(pos, condition, yes, no):
    # Pull a shared suffix out of a branch only if it comes from the very same
    # instruction and exactly one input differs. Preserve argument order.
    a, b = yes.get("children", []), no.get("children", [])
    if (
        a
        and len(a) == len(b)
        and yes["op"] == no["op"]
        and yes["offset"] == no["offset"]
        and yes["op"] != "choose"
    ):
        changed = [i for i, pair in enumerate(zip(a, b)) if pair[0] != pair[1]]
        if len(changed) == 1:
            i = changed[0]
            merged = list(a)
            merged[i] = choose(pos, condition, a[i], b[i])
            return dict(yes, children=merged)
    return node("choose", pos, condition, yes, no)


class Gap(Exception):
    pass


def extract(block, method, static, references, rows=()):
    """Trace successful returns, never run a target or sample any field values."""
    if "Exception table:" in block:
        return dict(gap="exception_handler", offset=0)
    ins = [
        (int(i), op, arg)
        for i, op, arg in re.findall(
            r"^\s*(\d+):\s+([a-z][a-z_0-9]*)([^\n]*)", block, re.M
        )
    ]
    if not ins:
        return dict(gap="no_code", offset=0)
    index = {pos: i for i, (pos, _, _) in enumerate(ins)}
    if len(ins) > MAX_STEPS:
        return dict(gap="budget", offset=0)
    if len(index) != len(ins) or list(index) != sorted(index) or ins[0][0]:
        return dict(gap="control_flow", offset=0)
    if not static and method.endswith(")Ljava/util/Set;"):
        selected = columns.selection([(i, op, arg.strip()) for i, op, arg in ins], rows)
        if selected:
            return dict(selection=selected)
    if not static and method.endswith(")I"):
        fold = columns.reduction([(i, op, arg.strip()) for i, op, arg in ins])
        if fold:
            return dict(fold=fold)
    initial = {} if static else {0: node("this", 0)}
    slot = int(not static)
    for i, arg in enumerate(parameters(method)):
        initial[slot] = node("parameter", 0, value=i)
        slot += 2 if arg in ("J", "D") else 1
    steps = 0
    pos = 0

    def trace(pc, stack, local, depth):
        nonlocal steps, pos
        while pc < len(ins):
            pos, op, arg = ins[pc]
            here = pos
            pc += 1
            steps += 1
            if depth > 10 or steps > MAX_STEPS:
                raise Gap("budget")
            access = re.fullmatch(r"[ia](load|store)(?:_([0-3]))?", op)
            if access:
                slot = int(access[2] or arg)
                if access[1] == "load":
                    stack.append(local[slot])
                else:
                    local[slot] = stack.pop()
            elif op == "aconst_null":
                stack.append(node("null", pos))
            elif op in ("ldc", "ldc_w") and "// String " in arg:
                # The value itself stays local, even for a string return.
                separator = {",": "comma", ";": "semicolon"}.get(
                    arg.partition("// String ")[2], "opaque_string"
                )
                stack.append(node(separator, pos))
            elif (value := number(op, arg.strip())) is not None and (
                not op.startswith("ldc") or "// int " in arg
            ):
                stack.append(node("literal", pos, value=int(value)))
            elif op == "getfield":
                stack.append(node("field", pos, stack.pop()))
            elif op == "getstatic":
                stack.append(node("static_field", pos))
            elif op == "checkcast":
                stack.append(node("cast", pos, stack.pop()))
            elif op == "ineg":
                stack.append(node("negate", pos, stack.pop()))
            elif op in ("aaload", "iaload", "iadd", "isub", "imul"):
                right, left = stack.pop(), stack.pop()
                kind = {"iadd": "add", "isub": "subtract", "imul": "multiply"}.get(
                    op, "array_index"
                )
                stack.append(node(kind, pos, left, right))
            elif op in (
                "invokevirtual",
                "invokeinterface",
                "invokespecial",
                "invokestatic",
            ):
                target = references.get(pos)
                if not target or target.endswith(")V") or target.startswith("["):
                    raise Gap("unresolved_call")
                direct = op == "invokestatic"
                size = len(parameters(target)) + int(not direct)
                if size > MAX_ARGS:
                    raise Gap("budget")
                args = [stack.pop() for _ in range(size)][::-1]
                kind = LIBRARY.get(target, "static_call" if direct else "call")
                stack.append(node(kind, pos, *args))
            elif op.startswith("if") or op in ("goto", "goto_w"):
                target = int(arg)
                if target <= pos:
                    raise Gap("cycle")
                if target not in index:
                    raise Gap("control_flow")
                if op.startswith("goto"):
                    pc = index[target]
                    continue
                test = op[2:]
                if test in ("null", "nonnull"):
                    condition = node(
                        "not_null" if test == "null" else "is_null", pos, stack.pop()
                    )
                elif test.startswith("_icmp"):
                    right, left = stack.pop(), stack.pop()
                    condition = node(INVERSE[test[5:]], pos, left, right)
                elif test in INVERSE:
                    left = stack.pop()
                    if test in ("eq", "ne") and left["op"] == "is_empty":
                        condition = left
                        if test == "ne":
                            pc, target = index[target], ins[pc][0]
                    else:
                        condition = node(
                            INVERSE[test], pos, left, node("literal", pos, value=0)
                        )
                else:
                    raise Gap("unsupported")
                yes = trace(pc, stack.copy(), local.copy(), depth + 1)
                no = trace(index[target], stack, local, depth + 1)
                pos = here
                result = choose(here, condition, yes, no)
                list(walk(result))
                return result
            elif op in ("ireturn", "areturn"):
                if len(stack) != 1:
                    raise Gap("stack")
                result = node("return_value", pos, stack.pop())
                list(walk(result))
                return result
            elif op != "nop":
                raise Gap("unsupported")
        raise Gap("control_flow")

    try:
        return dict(root=trace(0, [], initial, 0))
    except Gap as exc:
        return dict(gap=exc.args[0], offset=pos)
    except (KeyError, IndexError):
        return dict(gap="stack", offset=pos)
    except (ValueError, RecursionError):
        return dict(gap="budget", offset=pos)


def validate(returns, methods, sites, facts):
    """Reject loose text, references outside a method and invented library meanings."""

    def require(test):
        if not test:
            raise ValueError("invalid return evidence")

    def offset(i):
        return type(i) is int and 0 <= i <= 65535

    expected = {m for m in methods if not m.endswith(")V")}
    require(isinstance(returns, dict) and set(returns) == expected)
    refs = {(s["caller"], s["offset"]): s["callee"] for s in sites}
    for method, evidence in returns.items():
        require(isinstance(evidence, dict))
        if "selection" in evidence:
            require(set(evidence) == {"selection"} and "static" not in methods[method])
            columns.validate_selection(
                evidence["selection"], method, refs, facts.get(method, [])
            )
            continue
        if "fold" in evidence:
            require(set(evidence) == {"fold"} and "static" not in methods[method])
            columns.validate_reduction(
                evidence["fold"], method, refs, facts.get(method, [])
            )
            continue
        if "gap" in evidence:
            require(
                set(evidence) == {"gap", "offset"}
                and evidence["gap"] in GAPS
                and offset(evidence["offset"])
            )
            continue
        require(set(evidence) == {"root"})
        root = evidence["root"]
        require(isinstance(root, dict) and root.get("op") in ("choose", "return_value"))
        for item in walk(root):
            require(isinstance(item, dict) and offset(item.get("offset")))
            op, at = item.get("op"), item["offset"]
            children = item.get("children", [])
            require(isinstance(children, list))
            fields = {"op", "offset"}
            if op in ("literal", "parameter"):
                fields.add("value")
                v = item.get("value")
                require(type(v) is int and -(2**31) <= v < 2**31)
                if op == "parameter":
                    require(at == 0 and 0 <= v < len(parameters(method)))
            if op == "this":
                require(at == 0 and "static" not in methods[method])
            if op in INVOKE:
                target = refs.get((method, at))
                require(target and not target.endswith(")V"))
                require(
                    LIBRARY.get(target, op) == op
                    and (target in LIBRARY or op in ("call", "static_call"))
                )
                static = op in ("static_call", "abs", "parse_int")
                if target in methods:
                    require(static == ("static" in methods[target]))
                arity = len(parameters(target)) + int(not static)
            else:
                arity = ARITY.get(op)
            require(arity == len(children) <= MAX_ARGS)
            if children:
                fields.add("children")
            require(set(item) == fields)
