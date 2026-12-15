#!/usr/bin/env bash
# Isolated, paired trials on dky3. Supply the frozen, verified fixture outside this tree.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
base=${BASELINE:?absolute directory containing build, reference, site, bus_catalog and business-metadata}
out=${OUT:?fresh absolute trial directory}
[[ "$base" = /* && "$out" = /* && "$out/" != "$PWD/"* ]] || exit 2
image=sha256:ad6e7cb41641e2facdad15ee580fb50bbbd6e3f654830b051d17a4641761ab26
for f in build/report build/trial build/snapshot build/fixture/states site reference bus_catalog business-metadata;do test -s "$base/$f.json";done
mkdir "$out"
chown 10001:10001 "$out"
run_pair_member() {
    local port=$1 mode folder
    for mode in review objects classic split extended; do
        folder="$out/$port-$mode"
        if [[ "$mode" == review ]]; then folder="$out/$port";fi
        mkdir "$folder"
        chown 10001:10001 "$folder"
        local -a args=(--rm --pull never --read-only --cap-drop ALL --security-opt no-new-privileges
            --user 10001:10001 --tmpfs /tmp:size=512m -v "$PWD:/akg:ro" -w /akg
            -v "$base:/baseline:ro" -v "$folder:/work"
            -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONUNBUFFERED=1 -e PYTHONPATH=/akg:/akg/src
            --entrypoint /opt/data-gateway/.venv/bin/python)
        docker run "${args[@]}" --network bridge "$image" -m verification.national.site_compare "$port" "$mode" >"$folder.log" 2>&1
        docker run "${args[@]}" --network none "$image" -m verification.national.site_compare "$port" "$mode" --replay >>"$folder.log" 2>&1
    done
}
run_pair_member 8015 &
first=$!
run_pair_member 8016 &
second=$!
failed=0
wait "$first" || failed=1
wait "$second" || failed=1
if [[ "$failed" != 0 ]]; then exit 1;fi
docker run --rm --pull never --read-only --network none --cap-drop ALL --security-opt no-new-privileges \
    --user 10001:10001 -v "$PWD:/akg:ro" -w /akg -v "$out:/results:ro" \
    -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/akg:/akg/src \
    --entrypoint /opt/data-gateway/.venv/bin/python "$image" -m verification.national.compare_summary
