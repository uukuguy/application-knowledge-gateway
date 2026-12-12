"""Rebuild the public synthetic proposal outside the workbench, using the local JDK."""

import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

from analyzer.calls import scan
from analyzer.candidate import propose


def build():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        subprocess.run(
            [
                "javac",
                "--release",
                "17",
                "-g:none",
                "-proc:none",
                "-d",
                tmp,
                str(Path(__file__).parent / "java/Example.java"),
            ],
            check=True,
        )
        jar = root / "fixture.jar"
        with ZipFile(jar, "w") as archive:
            for path in sorted(root.rglob("*.class")):
                archive.writestr(
                    ZipInfo(path.relative_to(root).as_posix()), path.read_bytes()
                )
        report = scan(jar, "fixture/Bus.query:(Ljava/lang/String;)Ljava/lang/String;")
        return propose(
            report,
            "fixture/Example.list:(Lfixture/Access;)Ljava/lang/String;",
            "fixture",
            "list_records",
        )


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
