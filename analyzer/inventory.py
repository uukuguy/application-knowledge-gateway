"""Bounded class inventory for offline discovery. No application classpath."""

from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import os
import re
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path
from zipfile import ZipFile

from .calls import edges
from .columns import MAP_DESC
from . import (
    bootstrap,
    facts as observations,
    returns,
    iterables,
    pipelines,
    ordered_rows,
)

ENV = {
    k: v
    for k, v in os.environ.items()
    if k not in {"JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS", "CLASSPATH"}
}


def inspect(
    owner,
    out,
    facts=None,
    keys=(),
    logic=None,
    query_scan=None,
    patterns=None,
    functions=None,
    data=None,
    state_scan=None,
    projections=None,
):
    decl = re.search(
        r"^(?:[\w-]+ )*(?:class|interface|enum|record) ([\w.$]+)", out, re.M
    )
    if not decl or decl[1].replace(".", "/") != owner:
        raise ValueError("Invalid class or identity mismatch: " + owner)
    calls = list(edges(owner, out))
    bytecode = (
        bootstrap.ClassFile(data)
        if facts is not None or functions is not None or state_scan is not None
        else None
    )
    if bytecode and bytecode.owner != owner:
        raise ValueError("Class file does not match the declared owner")
    refs = defaultdict(dict)
    if logic is not None:
        for caller, offset, callee in calls:
            refs[caller][offset] = callee
    methods = {}
    gaps = []
    matches = list(re.finditer(r"^  (\S[^\n]*)\n    descriptor: (\(\S+)", out, re.M))
    for index, match in enumerate(matches):
        header, desc = match.groups()
        name = header.split("(")[0].split()[-1]
        if header == "static {};":
            name = "<clinit>"
        elif name == owner.replace("/", "."):
            name = "<init>"
        methods[owner + "." + name + ":" + desc] = sorted(
            set(header.split())
            & {"public", "abstract", "native", "static", "private", "protected"}
        )
        stop = matches[index + 1].start() if index + 1 < len(matches) else len(out)
        block = out[match.end() : stop]
        rows = observations.extract(block, keys) if facts is not None else []
        if bytecode and functions is not None:
            pipelines.inspect(
                functions,
                bytecode,
                owner + "." + name + ":" + desc,
                "static" in header.split(),
                block,
                rows,
            )
        if logic is not None and not desc.endswith(")V"):
            method = owner + "." + name + ":" + desc
            logic[method] = returns.extract(
                block, method, "static" in methods[method], refs[method], rows
            )
            if state_scan is not None:
                state_scan.inspect(
                    method, "static" in methods[method], block, bytecode, logic[method]
                )
            if patterns is not None and "gap" in logic[method]:
                pattern = iterables.extract(
                    block, method, "static" in methods[method], refs[method]
                )
                if pattern:
                    patterns[method] = pattern
            if projections is not None and "gap" in logic[method]:
                pattern = ordered_rows.extract(
                    block, method, "static" in methods[method]
                )
                if pattern:
                    projections[method] = pattern
        if query_scan is not None:
            mid = owner + "." + name + ":" + desc
            query_scan.inspect(mid, block, refs[mid], logic.get(mid, {}))
        if facts is not None:
            if desc != MAP_DESC or "static" not in header.split():
                rows = [r for r in rows if r[1] != "map_projection"]
            if (
                "public" in header.split()
                and "static" not in header.split()
                and not name.startswith("<")
            ):
                rows.extend(
                    [0, "implements", interface] for interface in bytecode.implements
                )
            if rows:
                facts[owner + "." + name + ":" + desc] = rows
        for offset in re.findall(r"^\s*(\d+):\s+invokedynamic\b", block, re.M):
            gaps.append(
                dict(
                    kind="dynamic_site",
                    caller=owner + "." + name + ":" + desc,
                    offset=int(offset),
                )
            )
    return methods, calls, gaps


def inventory(
    jars,
    facts=None,
    keys=(),
    logic=None,
    query_scan=None,
    patterns=None,
    functions=None,
    state_scan=None,
    projections=None,
):
    artifacts, gaps = [], []
    entries = defaultdict(list)
    total = count = 0
    if len(jars) > 1024:
        raise ValueError("Too many artifacts")
    for idx, jar in enumerate(jars):
        with jar.open("rb") as stream:
            raw = stream.read((256 << 20) + 1)
        if len(raw) > 256 << 20:
            raise ValueError("JAR size limit")
        artifacts.append(dict(id=idx, name=jar.name, sha256=sha256(raw).hexdigest()))
        with ZipFile(BytesIO(raw)) as archive:
            for item in archive.infolist():
                name = item.filename
                if name.endswith(".jar") or (
                    name.startswith("META-INF/versions/") and name.endswith(".class")
                ):
                    gaps.append(dict(kind="skipped_entry", artifact=idx, entry=name))
                    continue
                if not name.endswith(".class") or name.endswith(
                    ("module-info.class", "package-info.class")
                ):
                    continue
                owner = name.removeprefix("BOOT-INF/classes/").removeprefix(
                    "WEB-INF/classes/"
                )[:-6]
                total += item.file_size
                count += 1
                if (
                    item.file_size > 4 << 20
                    or total > 128 << 20
                    or count > 10000
                    or not re.fullmatch(r"[\w$/]+", owner)
                ):
                    raise ValueError("Invalid class entry or size limit")
                entries[owner].append((idx, archive.read(item)))
    classes, methods, sites = {}, {}, []
    pending = []
    for owner, versions in sorted(entries.items()):
        if len(versions) != 1:
            gaps.append(
                dict(
                    kind="duplicate_class",
                    owner=owner,
                    artifacts=[i for i, _ in versions],
                )
            )
            continue
        idx, data = versions[0]
        classes[owner] = dict(artifact=idx, sha256=sha256(data).hexdigest())
        pending.append((owner, data))
    with TemporaryDirectory() as tmp:
        for start in range(0, len(pending), 32):
            group = pending[start : start + 32]
            paths = []
            for i, (_, data) in enumerate(group):
                path = Path(tmp) / f"C{i}.class"
                path.write_bytes(data)
                paths.append(str(path))
            result = subprocess.run(
                ["javap", "-J-Duser.language=en", "-p", "-s", "-c", *paths],
                env=ENV,
                capture_output=True,
                text=True,
                timeout=90,
            )
            chunks = re.split(r"^}\s*$", result.stdout, flags=re.M)
            if result.returncode or len(chunks) != len(group) + 1:
                raise ValueError("Cannot inspect class batch")
            for (owner, data), out in zip(group, chunks):
                declarations, calls, skipped = inspect(
                    owner,
                    out,
                    facts,
                    keys,
                    logic,
                    query_scan,
                    patterns,
                    functions,
                    data,
                    state_scan,
                    projections,
                )
                methods.update(declarations)
                gaps.extend(skipped)
                for caller, offset, callee in calls:
                    if callee.startswith("[") and callee.endswith(
                        ".clone:()Ljava/lang/Object;"
                    ):
                        # JVM arrays do not define application methods.
                        continue
                    if caller not in declarations:
                        raise ValueError("Unknown caller " + caller)
                    sites.append(dict(caller=caller, offset=offset, callee=callee))
    return artifacts, classes, methods, sites, gaps
