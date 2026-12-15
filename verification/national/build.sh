#!/usr/bin/env bash
set -euo pipefail
umask 077
v=verification/national
out=${OUT:?private build directory}
sdk=${SDK:?site SDK JAR}
json=${FASTJSON:?site fastjson JAR}
python3 - "$out" <<'PYTHON'
from pathlib import Path
import sys
out = Path(sys.argv[1]).resolve()
if out.is_relative_to(Path.cwd()) or (out.exists() and any(out.iterdir())):
    raise SystemExit("use a fresh private directory outside the repository")
PYTHON
mkdir -p "$out/classes"
javac --release 8 -proc:none -g:none -encoding UTF-8 -cp "$sdk:$json" -d "$out/classes" "$v"/java/*.java "$v/Trial.java"
for i in Reader Policy Analysis Panel; do
  jar --create --file "$out/pulse-$i.jar" --date 2001-01-01T00:00:00Z -C "$out/classes" "pulse/$i.class"
done
jar --create --file "$out/trial.jar" --date 2001-01-01T00:00:00Z -C "$out/classes" trial
python3 -I dist/akg-scan.pyz "$out/pulse-Panel.jar" --dep "$out/pulse-Reader.jar" --dep "$out/pulse-Analysis.jar" --dep "$out/pulse-Policy.jar" --functions --states --allow-codes "$v/codes.txt" -o "$out/pulse.json"
site=/root/data-service/measure-data-service
{
  shasum -a 256 < "$sdk" | awk -v name="$site/measure-data-service.jar" '{print $1 "  " name}'
  shasum -a 256 < "$json" | awk -v name="$site/lib/fastjson-1.2.30.jar" '{print $1 "  " name}'
  (cd "$out" && shasum -a 256 pulse-*.jar trial.jar)
} > "$out/SHA256SUMS"
