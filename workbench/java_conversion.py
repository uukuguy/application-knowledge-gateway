"""Generate a single Java delegation boundary. Never load application code in AKG."""

from base64 import b64encode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile, ZipInfo

from akg.knowledge import digest
from .recovery import TYPE, walk

HOST = Path(__file__).with_name("java") / "Host.java"
PROVIDER = Path(__file__).with_name("java_provider.py")
BUS = "dcloud/bigdata/measure/DevMeasureHis"
TYPES = {
    "I": "integer",
    "Z": "boolean",
    "Ljava/lang/String;": "string",
    "Ljava/util/Map;": "object",
    "Ljava/util/Set;": "array",
}


def identifier(name):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*(?:/[A-Za-z_][A-Za-z_0-9]*)*", name):
        raise ValueError("unsupported Java identifier")
    return name.replace("/", ".")


def recover(report, entry, operator):
    standalone = operator and operator != entry
    try:
        (unit,) = [u for u in report["units"] if u["entry"] == entry]
        if standalone:
            # Direct static helpers must be witnessed in this exact call tree.
            root = report["returns"][entry]["root"]
            (call,) = [
                n
                for _, n in walk(root)
                if n["op"] == "static_call" and n["callee"] == operator
            ]
            allowed = {
                "return_value",
                "choose",
                "parameter",
                "literal",
                "abs",
                "state_code",
                "lt",
                "gt",
                "eq",
                "ge",
                "le",
                "ne",
            }
            if any(
                n["op"] not in allowed
                for _, n in walk(report["returns"][operator]["root"])
            ):
                raise ValueError
            entry = operator
        owner, signature = entry.split(".")
        method, descriptor = signature.split(":(")
        args, output = descriptor.split(")")
        params = TYPE.findall(args)
        if (
            "".join(params) != args
            or any(p not in ("I", "Z", "Ljava/lang/String;") for p in params)
            or not unit["anchors"]
            or any(not a.startswith(BUS + ".") for a in unit["anchors"])
            or "/" in method
            or entry not in report["facts"]
        ):
            raise ValueError
        chain = []
        current = BUS if standalone else owner
        while current != BUS:
            if current in chain or len(chain) >= 12:
                raise ValueError
            chain.append(current)
            (ctor,) = [m for m in report["facts"] if m.startswith(current + ".<init>:")]
            (current,) = re.fullmatch(r".+\.<init>:\(L([^;]+);\)V", ctor).groups()
        factory = identifier(owner) if standalone else "bus"
        for cls in reversed(chain):
            factory = f"new {identifier(cls)}({factory})"
        actual = []
        properties = {}
        for i, p in enumerate(params):
            name = f"arg{i}"
            spec = dict(
                type=TYPES[p], description=f"原入口第 {i + 1} 个参数，业务含义待核"
            )
            if p == "I":
                spec.update(minimum=-(2**31), maximum=2**31 - 1)
            properties[name] = spec
            value = f"args[{i}]"
            if p == "I":
                value = f"Integer.parseInt({value})"
            if p == "Z":
                value = f"Boolean.parseBoolean({value})"
            actual.append(value)
        injection = "" if standalone else identifier(BUS) + " bus, "
        guard = "" if standalone else "bus == null || "
        code = f"""package akg.bridge;

public final class Selected {{
    private Selected() {{}}
    public static Object invoke({injection}String[] args) throws Exception {{
        if ({guard}args.length != {len(params)}) throw new IllegalArgumentException();
        return {factory}.{identifier(method)}({", ".join(actual)});
    }}
}}
"""
        classes = set(chain) | {m.split(".")[0] for m in unit["evidence_methods"]}
        if standalone:
            classes = {owner}
        artifacts = sorted({report["classes"][c]["artifact"] for c in classes})
        return dict(
            entry=entry,
            anchors=[] if standalone else unit["anchors"],
            constructors=chain,
            dependencies=[report["artifacts"][i] for i in artifacts],
            properties=properties,
            output=TYPES[output],
            code=code,
            host=sha256(HOST.read_bytes()).hexdigest(),
            bridge=sha256(
                Path(__file__).with_name("java_provider.py").read_bytes()
            ).hexdigest(),
        )
    except (ValueError, KeyError, AttributeError, IndexError):
        return dict(gap="总线注入路径、入口签名或依赖尚不能唯一确定。")


def component_revisions(binding):
    """Content identities of the generated logic, input mapping and MCP host."""
    return dict(
        program=sha256(binding["code"].encode()).hexdigest(),
        adapter=digest(
            {
                "java": sha256(binding["adapter"].encode()).hexdigest(),
                "codec": binding["codec"],
                "reads": binding["reads"],
                "anchors": binding["anchors"],
            }
        ),
        host=digest([sha256(p.read_bytes()).hexdigest() for p in (HOST, PROVIDER)]),
    )


def export(info, fields, mode="java"):
    binding = info[mode]
    independent = mode == "independent"
    identity = [info["base"], fields, mode]
    if independent:
        components = component_revisions(binding)
        identity.extend([components, binding["entry"], binding["output"], info["gap"]])
    revision = digest(identity)
    label = "独立 Java · GOAS 合成总线" if independent else "待验证 Java 适配"
    props = binding["properties"]
    tool = dict(
        name=fields["name"] + "_" + revision[:12],
        description=f"{label} · {fields['title']}。{fields['description']}。待核事项包括{info['gap']}",
        inputSchema=dict(
            type="object",
            properties=props,
            required=list(props),
            additionalProperties=False,
        ),
        outputSchema=dict(
            type="object",
            properties=dict(
                result=dict(type=binding["output"]),
                revision=dict(type="string", const=revision),
            ),
            required=["result", "revision"],
            additionalProperties=False,
        ),
    )
    manifest = dict(
        tool=tool,
        revision=revision,
        source=info["sheet"]["source"],
        binding={
            k: v
            for k, v in binding.items()
            if k not in ("code", "adapter", "components")
        },
        production_authorized=False,
    )
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        if independent:
            archive.writestr(ZipInfo("BusinessProgram.java"), binding["code"])
            manifest["components"] = components
            manifest["program"] = dict(
                entry="akg.bridge.BusinessProgram.run",
                source_sha256=components["program"],
                adapter_sha256=sha256(binding["adapter"].encode()).hexdigest(),
                codec=binding["codec"],
            )
            module = "akg_independent_" + revision[:16]
            registration = dict(
                contract_version=1,
                id=module,
                title=fields["title"],
                provider="AKG isolated Java",
                version="1",
                description=tool["description"],
                metadata=dict(provider_id=module),
                implementation=dict(factory=module + ".provider:bind"),
                tools=[
                    dict(
                        name=tool["name"],
                        description=tool["description"],
                        input_schema=tool["inputSchema"],
                        output_schema=tool["outputSchema"],
                        annotations=dict(
                            readOnlyHint=True,
                            destructiveHint=False,
                            openWorldHint=False,
                        ),
                        environment_required=False,
                        execution=dict(
                            kind="local", target=module + ".provider:preview"
                        ),
                    )
                ],
            )
            archive.writestr(
                ZipInfo("gateway.json"),
                json.dumps(registration, ensure_ascii=False, indent=2),
            )
            archive.writestr(ZipInfo("__init__.py"), "")
        host = HOST.read_bytes()
        if not binding["anchors"]:
            host = host.replace(b"BusBinding.open(), ", b"")
        archive.writestr(ZipInfo("Host.java"), host)
        archive.writestr(
            ZipInfo("Selected.java"), binding["adapter" if independent else "code"]
        )
        archive.writestr(
            ZipInfo("provider.py"),
            PROVIDER.read_bytes(),
        )
        archive.writestr(
            ZipInfo("contract.json"), json.dumps(manifest, ensure_ascii=False, indent=2)
        )
        archive.writestr(
            ZipInfo("README.txt"),
            """Independent Java MCP project, verified only against the synthetic GOAS transport.
No original application JARs. The source signature in contract.json is for traceability.
Compile the business logic alone with javac -proc:none -d core BusinessProgram.java.
Call BusinessProgram.run(reader) with a trusted Reader for the fixed Input values in contract.json.
The reader supplies synthetic rows on demand. Selected.java adapts the synthetic SDK for MCP.
Use the matching SDK in sdk/ and a deployment-owned akg.bridge.BusBinding.open() returning DevMeasureHis.
The synthetic request keys and response codec do not establish production bindings.
Compile into an empty classes/ directory and run over stdio with Python and mcp 1.30.0:
javac -proc:none -cp "sdk/*" -d classes BusinessProgram.java Selected.java Host.java BusBinding.java
python -I provider.py
For isolated Data Gateway verification only, extract into a directory named after the id in gateway.json.
No production authorization or credentials included.
"""
            if independent
            else """Java delegation candidate. No production authorization.
For a pure static operator (anchors is empty), omit BusBinding.java and SDK.
Place matching original application JARs in lib/ and the approved SDK and its dependencies in sdk/.
Supply akg.bridge.BusBinding with static DevMeasureHis open() in BusBinding.java. Do not ship credentials.
On Linux or macOS, compile in an empty classes/ directory and run the MCP stdio service:
javac -proc:none -cp "lib/*:sdk/*" -d classes Selected.java Host.java BusBinding.java
python -I provider.py
Requires mcp 1.30.0. Java stdout is reserved for one JSON response. No live binding is included.
Bind the host's authorized DevMeasureHis instance to akg.bridge.Selected.invoke(bus, args).
Use provider.serve(invoke) with a trusted async adapter taking positional strings and returning the typed JSON result.
Do not accept a class name, implementation path, credentials, or a bus instance from MCP arguments.
Confirm request semantics, data window, caller permissions, outputs and failure paths before any live registration.
""",
        )
    raw = stream.getvalue()
    return dict(
        filename=tool["name"] + ("-independent.zip" if independent else "-java.zip"),
        sha256=sha256(raw).hexdigest(),
        archive=b64encode(raw).decode(),
    )
