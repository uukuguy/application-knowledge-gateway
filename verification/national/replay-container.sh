#!/usr/bin/env bash
# Restrict the input stream to replay artifacts. No gateway state or SDK is mounted.
set -euo pipefail
root=${1:?private input directory}
image=sha256:ad6e7cb41641e2facdad15ee580fb50bbbd6e3f654830b051d17a4641761ab26
wheel=service_bus_simulator-0.1.0-py3-none-any.whl
if [[ -f "$root/business-metadata.json" ]]; then
    wheel=service_bus_simulator-0.2.1-py3-none-any.whl
fi
files=(snapshot.json reference.json SHA256SUMS "$wheel" goas/{scan,report,trial,snapshot}.json)
for name in model-comparison.json model-checks.json stability.json ranking.json business-metadata.json LOCAL_SHA256SUMS; do
    if [[ -f "$root/$name" ]]; then files+=("$name"); fi
done
(cd "$root" && shasum -a 256 -c LOCAL_SHA256SUMS && shasum -a 256 -c SHA256SUMS)
for name in "${files[@]}"; do
    [[ -f "$root/$name" && ! -L "$root/$name" ]] || exit 2
done
COPYFILE_DISABLE=1 tar -C "$root" -cf - "${files[@]}" |
docker run --rm -i --pull never --platform linux/amd64 --network none --read-only \
  --cap-drop ALL --security-opt no-new-privileges --user 10001:10001 \
  --tmpfs /tmp:size=512m -v "$PWD:/akg:ro" -w /akg \
  -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH="/akg:/akg/src:/tmp/input/$wheel" \
  -e PATH=/opt/data-gateway/.venv/bin:/usr/local/bin:/usr/bin:/bin \
  --entrypoint /bin/sh "$image" -ec '
    umask 077
    mkdir /tmp/input
    tar -xf - -C /tmp/input
    python -c "import platform,sqlite3; print(platform.machine(),platform.python_version(),sqlite3.sqlite_version)"
    python -m verification.national.offline /tmp/input'
