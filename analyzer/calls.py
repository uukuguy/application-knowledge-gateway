"""Offline JVM call-site inventory. Never load classes or expose disassembly in reports."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

CALL = re.compile(
    r"^\s*(\d+):\s+invoke(?:interface|static|special|virtual)\s+[^/]+"
    r"// (?:InterfaceMethod|Method) (\S+):(\(\S+)$"
)


def edges(owner, output):
    """Read only method headers, descriptors and explicit JVM invocation instructions."""
    method = caller = None
    for line in output.splitlines():
        if re.match(r"^  \S", line):
            caller = method = None
            if line.strip() == "static {};":
                method = "<clinit>"
            elif "(" in line:
                name = line.split("(", 1)[0].split()[-1]
                method = "<init>" if name == owner.replace("/", ".") else name
        if method and line.strip().startswith("descriptor: ("):
            caller = owner + "." + method + ":" + line.split()[-1]
        match = CALL.match(line)
        if caller and match:
            offset, target, descriptor = match.groups()
            target = target.replace('"', "")
            if "." not in target:
                target = owner + "." + target
            yield (caller, int(offset), target + ":" + descriptor)


def scan(jar, anchor, depth=2):
    if not re.fullmatch(r"[\w$/]+\.[\w$]+:\([^)]*\)\S+", anchor) or depth not in (
        0,
        1,
        2,
    ):
        raise ValueError("Expected owner/name.method:(descriptor)return and depth 0..2")
    with jar.open("rb") as stream:
        content = stream.read((256 << 20) + 1)
    if len(content) > 256 << 20:
        raise ValueError("JAR exceeds offline analysis limit")
    digest = sha256(content).hexdigest()
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        not in {"JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS", "CLASSPATH"}
    }
    entries, skipped = {}, []
    with ZipFile(BytesIO(content)) as archive, TemporaryDirectory() as tmp:
        total = 0
        for item in archive.infolist():
            name = item.filename
            if (
                name.endswith(".jar")
                or name.startswith("META-INF/versions/")
                and name.endswith(".class")
            ):
                skipped.append(name)
                continue
            if not name.endswith(".class") or name.endswith(
                ("module-info.class", "package-info.class")
            ):
                continue
            owner = name.removeprefix("BOOT-INF/classes/").removeprefix(
                "WEB-INF/classes/"
            )[:-6]
            total += item.file_size
            if (
                item.file_size > 4 << 20
                or total > 128 << 20
                or len(entries) >= 10000
                or owner in entries
                or not re.fullmatch(r"[\w$/]+", owner)
            ):
                raise ValueError("Ambiguous class entry or analysis limit exceeded")
            entries[owner] = archive.read(item)
        target_file = Path(tmp) / "Candidate.class"
        graph = {}
        level = {anchor}
        seen = set()
        paths = []
        for distance in range(depth + 1):
            owners = {key.split(".", 1)[0].encode() for key in level}
            for owner, data in entries.items():
                if owner in graph or not any(token in data for token in owners):
                    continue
                target_file.write_bytes(data)
                result = subprocess.run(
                    [
                        "javap",
                        "-J-Duser.language=en",
                        "-p",
                        "-s",
                        "-c",
                        str(target_file),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=12,
                    env=env,
                )
                if result.returncode:
                    raise ValueError("Cannot inspect class " + owner)
                declaration = re.search(
                    r"^(?:[\w-]+ )*(?:class|interface|enum|record) ([\w.$]+)",
                    result.stdout,
                    re.MULTILINE,
                )
                if not declaration or declaration[1].replace(".", "/") != owner:
                    raise ValueError("Class identity does not match JAR entry " + owner)
                graph[owner] = list(edges(owner, result.stdout))
            callers = set()
            for owner, calls in graph.items():
                for caller, offset, callee in calls:
                    if callee in level:
                        paths.append(
                            {
                                "caller": caller,
                                "offset": offset,
                                "callee": callee,
                                "wrapper_depth": distance,
                                "class_sha256": sha256(entries[owner]).hexdigest(),
                            }
                        )
                        callers.add(caller)
            seen.update(level)
            level = callers - seen
            if not level:
                break
    return {
        "schema": "akg.calls/1",
        "jar_sha256": digest,
        "anchor": anchor,
        "classes": len(entries),
        "calls": paths,
        "skipped_entries": skipped,
        "max_wrapper_depth": depth,
        "coverage": "static_candidates_only",
        "executable": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Locate explicit JVM references in an authorized application JAR"
    )
    parser.add_argument("jar", type=Path)
    parser.add_argument("anchor", help="owner/name.method:(descriptor)return")
    parser.add_argument("--depth", type=int, default=2, choices=[0, 1, 2])
    args = parser.parse_args()
    print(
        json.dumps(
            scan(args.jar, args.anchor, args.depth), ensure_ascii=False, indent=2
        )
    )
