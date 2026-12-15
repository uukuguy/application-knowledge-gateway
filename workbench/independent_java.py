"""Emit Java source from a closed computation plan and a verified synthetic transport."""

import re

from .tool_plan import require

# The scanner does not capture SDK setters and row delimiters. These implementation
# fingerprints bound the wire codec to the audited synthetic reader and repository.
CODEC = {
    "goas/BusReader": "f505b59fe5193da97784b9dd3cfc592e3c7041ed80c0679c7e81da2dd01ad244",
    "goas/Repository": "0b556441194469ed0151728fdac358a41d35171c2a73c337e57c68f1cb7f3fcc",
}
SDK = r"dcloud/bigdata/measure/DevMeasureHis\.([A-Za-z][a-zA-Z0-9]*):\(Ldcloud/bigdata/measure/MeasDataRequest;\)Lcom/alibaba/fastjson/JSONObject;"


def read_binding(report, source, anchors):
    def calls(caller):
        return [(i, c) for i, c in enumerate(report["calls"]) if c["caller"] == caller]

    (first,) = [
        (i, c) for i, c in calls(source) if c["callee"].startswith("goas/BusReader.")
    ]
    (last,) = [(i, c) for i, c in calls(first[1]["callee"]) if c["callee"] in anchors]
    keys = [
        v
        for i, c in (first, last)
        for offset, k, v in report["facts"][c["caller"]]
        if k == "string_argument" and offset in report["argument_paths"][i]
    ]
    (key,) = keys
    match = re.fullmatch(SDK, last[1]["callee"])
    require(match and re.fullmatch("[a-zA-Z0-9_]{1,64}", key))
    return dict(method=match[1], key=key, sites=[first[0], last[0]])


def generate(report, binding, plan):
    """Emit no references to application classes, even for nested computations."""
    if (
        not plan
        or not binding.get("code")
        or binding.get("properties")
        or not binding.get("anchors")
    ):
        return None
    if any(report["classes"].get(c, {}).get("sha256") != h for c, h in CODEC.items()):
        return None
    try:
        return emit(report, binding, plan)
    except (ValueError, TypeError, IndexError, KeyError):
        return None


def emit(report, binding, plan):
    require(
        plan["units"][0] == binding["entry"] and plan["shape"] in ("integer", "array")
    )
    reads = {
        source: read_binding(report, source, binding["anchors"])
        for source in plan["sources"]
    }
    require(len({r["sites"][0] for r in reads.values()}) == len(reads))
    methods = []

    require(reads)
    for i, r in enumerate(reads.values()):
        r["input"] = f"INPUT_{i}"

    def read(source):
        return f"bus.read(Input.{reads[source]['input']})"

    def fold(node):
        op, x, y, *scales = node
        (pair,) = [
            s
            for s in report["operand_sources"]
            if s["method"] in plan["units"]
            and report["calls"][s["x"]["path"][0]]["callee"] == x["source"]
            and report["calls"][s["y"]["path"][0]]["callee"] == y["source"]
        ]
        require(pair["y"]["source"] < pair["x"]["source"])
        for side, spec in (("x", x), ("y", y)):
            require(pair[side]["path"][1:] == reads[spec["source"]]["sites"])
            require(
                all(
                    type(spec[k]) is int and 0 <= spec[k] < 64
                    for k in ("column", "key")
                )
            )
        if op == "select":
            a, b = scales
            require(all(type(v) is int and 0 < v <= 999999 for v in scales))
            declaration = "Set<String> result = new TreeSet<>();"
            action = f"""if (reference == null || reference <= 0) throw new IllegalStateException("missing rating");
            if (Math.abs(Long.parseLong(row[{x["column"]}])) * {a}L >= reference * {b}L) result.add(id);"""
            result = "Set<String>"
        else:
            declaration = "int result = 0;"
            action = f"result += reference * Integer.parseInt(row[{x['column']}]);"
            result = "int"
        name = f"compute{len(methods)}"
        methods.append(f"""
    private static {result} {name}(Reader bus) throws Exception {{
        Map<String,Integer> refs = new LinkedHashMap<>();
        for (String[] row : rows({read(y["source"])}))
            refs.put(row[{y["key"]}], Integer.parseInt(row[{y["column"]}]));
        {declaration}
        for (String[] row : rows({read(x["source"])})) {{
            String id = row[{x["key"]}];
            Integer reference = refs.get(id);
            {action}
        }}
        return result;
    }}
""")
        return name + "(bus)"

    def expression(node):
        op, *args = node
        if op in ("sum", "select"):
            return fold(node)
        if op == "read":
            require(plan["sources"][args[0]] == "text")
            return f"frame.value{list(reads).index(args[0])}(bus)"
        if op == "literal":
            require(type(args[0]) is int and 0 <= args[0] < 32)
            return str(args[0])
        patterns = {
            "index": "{}[{}]",
            "split": '{}.split(",", -1)',
            "empty": "{}.isEmpty()",
            "int": "Integer.parseInt({})",
            "abs": "Math.abs({})",
            "if": "({} ? {} : {})",
            "subtract": "({} - {})",
            "add": "({} + {})",
        }
        return patterns[op].format(*(expression(v) for v in args))

    formula = expression(plan["expression"])
    # Repeated references in a projected expression share one original read.
    # A fallback is fetched lazily, only if its branch is taken.
    access = []
    for i, source in enumerate(reads):
        if plan["sources"][source] == "text":
            require(
                sum(
                    c["callee"] == source and c["caller"] in plan["units"]
                    for c in report["calls"]
                )
                == 1
            )
            access.append(f"""
    private boolean loaded{i};
    private String raw{i};
    private String value{i}(Reader bus) throws Exception {{
        if (!loaded{i}) {{
            raw{i} = {read(source)};
            loaded{i} = true;
        }}
        return raw{i};
    }}
""")
    frame = "BusinessProgram frame = new BusinessProgram();" if access else ""
    if methods:
        methods.append("""
    private static List<String[]> rows(String raw) {
        List<String[]> rows = new ArrayList<>();
        if (raw != null && !raw.isEmpty())
            for (String row : raw.split(";")) rows.add(row.split(",", -1));
        return rows;
    }
""")
    inputs = ", ".join(r["input"] for r in reads.values())
    code = f"""package akg.bridge;

import java.util.*;

// Synthetic GOAS row format. Each invocation owns its lazy read state.
public final class BusinessProgram {{
    private BusinessProgram() {{}}
    public enum Input {{ {inputs} }}
    public interface Reader {{
        String read(Input input) throws Exception;
    }}
{"".join(access + methods)}
    public static Object run(Reader bus) throws Exception {{
        Objects.requireNonNull(bus);
        {frame}
        return {formula};
    }}
}}
"""
    cases = "\n".join(
        f'                case {r["input"]}: return (String) bus.{r["method"]}(request("{r["key"]}")).get("rows");'
        for r in reads.values()
    )
    adapter = f"""package akg.bridge;

import dcloud.bigdata.measure.DevMeasureHis;
import dcloud.bigdata.measure.MeasDataRequest;

public final class Selected {{
    private Selected() {{}}
    private static MeasDataRequest request(String key) {{
        MeasDataRequest request = new MeasDataRequest();
        request.setDataSourceId(key);
        return request;
    }}
    public static Object invoke(DevMeasureHis bus, String[] args) throws Exception {{
        if (bus == null || args.length != 0) throw new IllegalArgumentException();
        return BusinessProgram.run(input -> {{
            switch (input) {{
{cases}
                default: throw new IllegalArgumentException();
            }}
        }});
    }}
}}
"""
    return dict(
        binding,
        code=code,
        adapter=adapter,
        dependencies=[],
        constructors=[],
        mode="independent",
        codec="goas-synthetic/1",
        reads=list(reads.values()),
    )
