#!/usr/bin/env bash
set -euo pipefail
umask 077
v=verification/national
out=${OUT:?paired GOAS build}
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
test "$(shasum -a 256 < "$SDK" | cut -d' ' -f1)" = "$SDK_JAR_SHA"
test "$(shasum -a 256 < "$FASTJSON" | cut -d' ' -f1)" = "$FASTJSON_SHA"
javac --release 8 -proc:none -g:none -Xlint:-options -cp "$out/goas-common.jar:$out/goas-repository.jar:$out/goas-service.jar:$SDK:$FASTJSON" -d "$temp" "$v/GoasBus.java"
jar --create --file "$out/adapter.jar" --date 2001-01-01T00:00:00Z -C "$temp" trial
site=/root/data-service/measure-data-service
{
  echo "$SDK_JAR_SHA  $site/measure-data-service.jar"
  echo "$FASTJSON_SHA  $site/lib/fastjson-1.2.30.jar"
  (cd "$out" && shasum -a 256 goas-*.jar adapter.jar)
} >"$out/SHA256SUMS"
