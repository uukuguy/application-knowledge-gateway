"""Join observations to exact JVM sites. Equality checks never export raw provider values."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
import re
import struct
from workbench.recovery import walk
from workbench import selector_boundary, step_checks

from .fixture import ENTRIES, check, functions, key, sets, state_eval

ANCHOR = "dcloud/bigdata/measure/DevMeasureHis."
APIS = {
    "java/lang/Integer.parseInt:(Ljava/lang/String;)I": "parse_integer",
    "java/lang/Long.parseLong:(Ljava/lang/String;)J": "parse_long",
    "java/util/Map.put:(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;": "put",
    "java/util/Map.merge:(Ljava/lang/Object;Ljava/lang/Object;Ljava/util/function/BiFunction;)Ljava/lang/Object;": "merge",
    "java/util/Set.contains:(Ljava/lang/Object;)Z": "contains",
}
PIPELINES = {
    "java/util/stream/Stream.filter:(Ljava/util/function/Predicate;)Ljava/util/stream/Stream;": "filter_rows",
    "java/util/stream/Stream.map:(Ljava/util/function/Function;)Ljava/util/stream/Stream;": "map_rows",
}
ERRORS = {"<number>", "<index>", "<null>", "<guard>"}


@dataclass
class Frame:
    method: str
    path: list
    arguments: list = field(default_factory=list)
    call: tuple | None = None
    request: str | None = None
    response: str | None = None
    dynamic: set = field(default_factory=set)
    callback: dict | None = None
    leaves: dict = field(default_factory=dict)


def method_args(method):
    types = method.split(":(", 1)[1].split(")")[0]
    parts = re.findall(r"\[?L[^;]+;|[IZ]", types)
    check("".join(parts) == types, "unsupported method signature")
    return len(parts)


def values(rows, n, required_kind=None):
    output = []
    for _ in range(n):
        tag, kind, token = next(rows)
        check(
            tag == "value"
            and kind
            in (
                "integer",
                "row",
                "text",
                "list",
                "map",
                "request",
                "set",
                "null",
                "double_bits",
            )
            and (required_kind is None or kind == required_kind)
            and re.fullmatch("[0-9a-f]{64}", token),
            "invalid value marker",
        )
        output.append(token)
    return output


def java_token(salt, v):
    if type(v) is list:
        v = "[" + ", ".join(v) + "]"
    if type(v) is bool:
        v = int(v)
    return key(salt, v)


def guard_sites(report, method):
    """Match the recovered missing/nonpositive guard to two actual JVM tests."""
    (source,) = [s["y"] for s in report["operand_sources"] if s["method"] == method]
    end = source["throw_if_null_or_nonpositive"]
    tests = [
        (pc, *test.split(":"))
        for pc, kind, test in report["facts"][method]
        if kind == "jump" and source["get"] < pc < end
    ]
    check(len(tests) == 2, "ambiguous guard")
    (p, first, target), (q, second, resume) = tests
    check(
        first == "null"
        and second == "gt"
        and q < int(target) < end < int(resume)
        and [end, "operation", "throw"] in report["facts"][method],
        "unexpected guard encoding",
    )
    return p, q


def expected(fixture, name, inputs, args, salt, *, argument_trace=None):
    entry = ENTRIES[name]
    desired = defaultdict(list)
    # The static normalizer expresses isEmpty() positively even for IFNE. Its
    # first child then corresponds to the jump target, not the next instruction.
    inverted = {
        (method, node["offset"])
        for method, ret in fixture.report["returns"].items()
        if "root" in ret
        for _, node in walk(ret["root"])
        if node["op"] == "choose"
        and node["children"][0]["op"] == "is_empty"
        and any(
            at == node["offset"] and kind == "jump" and test.startswith("ne:")
            for at, kind, test in fixture.report["facts"].get(method, [])
        )
    }

    def observe(kind, method, offset, value):
        if kind == "pipeline" and method != entry:
            # The synthetic interpreter evaluates its other two streams on empty inputs.
            return
        if kind == "guard":
            p, q = guard_sites(fixture.report, method)
            desired["choice", method, p].append(value is not None)
            if value is not None:
                desired["choice", method, q].append(value <= 0)
            return
        if kind == "merge":

            def bits(x):
                return key(
                    salt, format(int.from_bytes(struct.pack(">d", x), "big"), "x")
                )

            k, incoming, result = value
            value = (java_token(salt, k), bits(incoming), bits(result))
        if kind == "fold":
            op, total = value
            value = (
                {"fold_add": "IADD", "fold_subtract": "ISUB"}[op],
                java_token(salt, total),
            )
        if kind == "choice" and (method, offset) in inverted:
            value = not value
        if kind == "arguments":
            if argument_trace is not None:
                for i, v in enumerate(value):
                    key_ = (method, offset, i)
                    check(key_ not in argument_trace, "ambiguous helper invocation")
                    argument_trace[key_] = v
            value = [java_token(salt, v) for v in value]
        if kind == "callback":
            actual, result = value
            decision = fixture.report["returns"][method]["root"]["children"][0]
            if decision["op"] == "choose" and [
                c.get("value") for c in decision["children"][1:]
            ] == [1, 0]:
                desired["choice", method, decision["offset"]].append(bool(result))
            value = ([java_token(salt, v) for v in actual], java_token(salt, result))
        desired[kind, method, offset].append(value)

    program, material = fixture.located, fixture.inputs
    if entry in functions.ENTRIES:
        selected = ("stations", "lines", "loads")[functions.ENTRIES.index(entry)]
        case = (
            *(
                inputs[k] if k == selected else ""
                for k in ("stations", "lines", "loads")
            ),
            args[0] if args else 0,
        )
        out = functions.reproduce(program, material, [case], observe=observe)[0][
            functions.ENTRIES.index(entry)
        ]
    elif entry == sets.ENTRY:
        out = sets.reproduce(program, material, inputs, [args], observe=observe)[0]
        if out not in ERRORS:
            out = "[" + out.replace(",", ", ") + "]"
    else:
        out = state_eval.reproduce(
            program, material, [inputs], observe=observe, entries=(entry,)
        )[0][0]
    return out, desired


def process(
    fixture, name, inputs, args, rows, salt, desired, *, choices=None, projection=None
):
    report = fixture.report
    entry = ENTRIES[name]
    unit = next(u for u in report["units"] if u["entry"] == entry)
    by_site = {
        (c["caller"], c["offset"], c["callee"]): i
        for i, c in enumerate(report["calls"])
        if i in unit["site_ids"]
    }
    funcs = {
        x["target"]: x
        for x in report.get("functions", {}).get("sites", [])
        if x["caller"] == entry
        and x["status"] == "consumed"
        and x["target"].startswith("goas/")
    }
    consumers = {f["consumer"]: f for f in funcs.values()}
    frames = []
    events = iter(rows[:-1])
    accesses = []
    visited = Counter()
    operations = Counter()
    outcomes = defaultdict(list)
    flow = defaultdict(list)
    callbacks = Counter()
    args_seen = []
    ended = False
    last = None
    for e in events:
        tag = e[0]
        if tag == "enter":
            _, method = e
            par = values(events, method_args(method))
            route = []
            callback = None
            if not frames:
                check(
                    not ended
                    and method == entry
                    and par == [java_token(salt, a) for a in args],
                    "wrong entry or arguments",
                )
            else:
                parent = frames[-1]
                route = parent.path.copy()
                check(parent.call, "missing caller")
                pos, target, site = parent.call
                if method != target:
                    callback = funcs.get(method)
                    check(
                        callback
                        and callback["caller"] == parent.method
                        and callback["offset"] in parent.dynamic,
                        "callback not bound at this call site",
                    )
                    callbacks[method] += 1
                elif site is not None:
                    route.append(site)
                if ("arguments", method, pos) in desired:
                    flow["arguments", method, pos].append(par)
                    args_seen.extend(
                        dict(
                            method=method, call=pos, parameter=i, matched=value == given
                        )
                        for i, (value, given) in enumerate(
                            zip(par, desired["arguments", method, pos][0], strict=True)
                        )
                    )
            frames.append(Frame(method, route, arguments=par, callback=callback))
            visited[method] += 1
            continue
        check(frames, "orphan event")
        f = frames[-1]
        if tag == "call":
            _, s, target = e
            pc = int(s)
            site = by_site.get((f.method, pc, target))
            if target.startswith(ANCHOR):
                check(site is not None, "unbound anchor")
            f.call = (pc, target, site)
            if target in APIS:
                operations[f.method, pc, APIS[target]] += 1
            if target in PIPELINES:
                link = consumers.get(pc)
                check(
                    link and link["caller"] == f.method and link["offset"] in f.dynamic,
                    "unbound stream consumer",
                )
                flow["pipeline", f.method, pc].append(
                    (PIPELINES[target], link["offset"])
                )
        elif tag == "merge":
            pc = int(e[1])
            check(
                f.call and f.call[0] == pc and APIS.get(f.call[1]) == "merge",
                "unbound merge",
            )
            k = values(events, 1, "text")[0]
            incoming = values(events, 1, "double_bits")[0]
            check(next(events) == ["merged", str(pc)], "missing merge result")
            result = values(events, 1, "double_bits")[0]
            flow["merge", f.method, pc].append((k, incoming, result))
        elif tag == "step":
            _, position, op = e
            check(op in ("IADD", "ISUB"), "unexpected accumulator instruction")
            flow["fold", f.method, int(position)].append(
                (op, values(events, 1, "integer")[0])
            )
        elif tag == "dynamic":
            f.dynamic.add(int(e[1]))
        elif tag == "read":
            _, operation, request, token, reply = e
            check(f.call and request in inputs, "missing request")
            pc, target, site = f.call
            check(
                site is not None
                and target.startswith(ANCHOR + operation + ":")
                and token == f.request == key(salt, request)
                and reply == key(salt, inputs[request]),
                "request or response not correlated",
            )
            path = f.path + [site]
            check(
                report["calls"][path[0]]["caller"] == entry
                and all(
                    report["calls"][a]["callee"] == report["calls"][b]["caller"]
                    for a, b in zip(path, path[1:])
                ),
                "incomplete runtime path",
            )
            f.response = reply
            accesses.append(
                dict(
                    path=path,
                    key=request,
                    anchor=target,
                    rows=inputs[request].count(";") + 1 if inputs[request] else 0,
                )
            )
        elif tag == "jump":
            _, pos, op, jump, nxt = e
            pc = int(pos)
            land, destination = next(events)
            check(
                land == "land" and destination in (jump, nxt),
                "missing branch successor",
            )
            if op not in ("GOTO", "GOTO_W"):
                check(op.startswith("IF"), "unsupported branch")
                outcomes[f.method, pc, op, int(jump), int(nxt)].append(
                    destination == nxt
                )
                flow["choice", f.method, pc].append(destination == nxt)
                if choices is not None:
                    choices.append((f.method, pc, destination == nxt))
        elif tag == "land":
            continue
        elif tag == "exit":
            val = values(events, 1)[0]
            frames.pop()
            if f.callback:
                flow["callback", f.method, f.callback["offset"]].append(
                    (f.arguments, val)
                )
            if f.response is not None:
                check(
                    f.response == val, "read return did not flow to the wrapper result"
                )
            if frames:
                parent = frames[-1]
                if f.method.endswith(")Ldcloud/bigdata/measure/MeasDataRequest;"):
                    check(f.arguments == [val], "request key changed before dispatch")
                    parent.request = val
            else:
                ended = True
                last = val
        else:
            raise ValueError("unknown event")
    result, token = rows[-1]
    check(
        accesses
        and (
            (
                result == "done"
                and ended
                and not frames
                and (name == "demand" or last == token)
            )
            or (
                result == "error"
                and frames
                and not ended
                and token in {"number", "index", "guard", "null"}
            )
        ),
        "partial or invalid observation",
    )
    branches = []
    for (method, pc, op, target, nxt), flags in sorted(outcomes.items()):
        checkkey = ("choice", method, pc)
        compared = checkkey in desired
        branches.append(
            dict(
                method=method,
                offset=pc,
                opcode=op,
                target=target,
                next=nxt,
                jumped=flags.count(False),
                fell_through=flags.count(True),
                verified=flags == desired[checkkey] if compared else None,
            )
        )
    callbacks_view = []
    projections = []
    for method, link in funcs.items():
        checkkey = ("callback", method, link["offset"])
        actual = flow[checkkey]
        if link["role"] == "map":
            projections.append([value for _, value in actual])
        callbacks_view.append(
            dict(
                method=method,
                offset=link["offset"],
                role=link["role"],
                calls=callbacks[method],
                returns=len(actual),
                verified=actual == desired.get(checkkey, []),
            )
        )
    # An unpredicted intermediate result is also a mismatch. Ignore ordinary
    # integer arithmetic outside identified reductions.
    comparisons = dict(desired)
    for method, pc, kind in step_checks.sites(report, unit):
        k = kind, method, pc
        if k in flow:
            comparisons.setdefault(k, [])
    details = {}
    if name in ("circuits", "stations") and result == "done":
        check(len(projections) == 1, "unresolved map output")
        details["result_rows"] = len(projections[0])
    if projection is not None:
        check(
            name == "circuits" and len(projections) == 1 and result == "done",
            "expected a completed selector",
        )
        # Compare each element with the ordered Java callback result under
        # this invocation's salt. Neither tokens nor identifiers leave here.
        details["projection_matches"] = projections[0] == [
            java_token(salt, value) for value in projection
        ]
    return dict(
        **details,
        reads=accesses,
        branches=branches,
        callbacks=callbacks_view,
        arguments=args_seen,
        methods=[dict(method=m, calls=n) for m, n in sorted(visited.items())],
        operations=[
            dict(method=m, offset=pc, operation=op, count=n)
            for (m, pc, op), n in sorted(operations.items())
        ],
        comparisons=[
            dict(
                kind=k[0],
                method=k[1],
                offset=k[2],
                expected_count=len(v),
                observed_count=len(flow[k]),
                match=flow[k] == v,
            )
            for k, v in sorted(comparisons.items())
        ],
    )


def run(
    fixture,
    name,
    inputs,
    args=(),
    *,
    synthetic,
    argument_groups=None,
    choices=None,
    projection=None,
):
    """Perform an unmodified execution, an observed execution and a separate IR evaluation."""
    check(
        synthetic or (argument_groups is None and choices is None),
        "trial grouping requires synthetic inputs",
    )
    reference, first = fixture.invoke(name, inputs, args, trace=False)
    rows, salt = fixture.invoke(name, inputs, args)
    trace = {} if argument_groups is not None else None
    output, desired = expected(fixture, name, inputs, args, salt, argument_trace=trace)

    def agrees(result, secret):
        if output in ERRORS:
            return result[-1] == ["error", output[1:-1]]
        return result[-1] == ["done", key(secret, output)]

    evidence = process(
        fixture,
        name,
        inputs,
        args,
        rows,
        salt,
        desired,
        choices=choices,
        projection=projection,
    )
    original = agrees(reference, first)
    observed = agrees(rows, salt)
    if projection is not None:
        # Also check the unmodified JVM's text using the recovered renderer.
        # Never infer the list by splitting it or launch a third JVM.
        joined = fixture.report["returns"][ENTRIES[name]]["root"]["children"][0]
        check(joined["op"] == "join_text", "unexpected projection consumer")
        symbol = joined["children"][1]["op"]
        check(symbol in selector_boundary.SEPARATORS, "unknown separator")
        rendered = selector_boundary.SEPARATORS[symbol].join(projection)
        evidence["projection_matches"] &= reference[-1] == [
            "done",
            key(first, rendered),
        ]
    covered = all(r["match"] for r in evidence["comparisons"]) and all(
        c["verified"] for c in evidence["callbacks"]
    )
    if trace is not None:
        # Only assign equivalence groups after comparing same-run salted JVM
        # values against the interpreter. Never persist either side of the pair.
        check(original and observed and covered, "unmatched synthetic helper trace")
        for row in evidence["arguments"]:
            k = (row["method"], row["call"], row["parameter"])
            check(row["matched"] and k in trace, "unchecked helper value")
            values = argument_groups.setdefault(k, {})
            value = trace.pop(k)
            row["group"] = values.setdefault((type(value), value), len(values))
        check(not trace, "missing helper argument")
    compared = bool(evidence["comparisons"])
    passed = (
        original and observed and covered and evidence.get("projection_matches", True)
    )
    return dict(
        **evidence,
        original_matches=original,
        observed_matches=observed,
        path_matches=covered if compared else None,
        status="match" if passed else "different",
        outcome="returned" if rows[-1][0] == "done" else rows[-1][1],
        **({"synthetic_result": output} if synthetic else {}),
    )
