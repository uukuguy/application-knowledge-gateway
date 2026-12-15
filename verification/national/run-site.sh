#!/usr/bin/env bash
# Run on the trial host. Isolate fresh artifacts, credentials, source rows and model review.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
mode=${1:-fresh}
site=${OUT:?absolute private experiment directory}
jdk=${SITE_JDK:?absolute path to an offline Linux JDK 25}
[[ "$site" = /* && "$jdk" = /* && "$site/" != "$PWD/"* ]] || exit 2
image=${SITE_IMAGE:-data-gateway:1.1.0-20261213-sanqu-trial-r2-amd64}
sdk=/root/data-service/measure-data-service
seed=/data/akg-dky3-dev/runtime/private/instances.json
case "$mode" in
  fresh)
    mkdir -p dist
    mkdir "$site"
    mkdir "$site"/{sdk,work,state,dist}
    cp "$sdk/measure-data-service.jar" "$site/sdk/SDK.jar"
    cp "$sdk/lib/fastjson-1.2.30.jar" "$site/sdk/FASTJSON.jar"
    chown -R 10001:10001 "$site"/{sdk,work,state,dist}
    ;;
  portable)
    baseline=${BASELINE:?absolute path to the verified bus work directory}
    window=${WINDOW_DIR:?private directory containing read.json}
    [[ "$baseline" = /* && "$window" = /* ]] || exit 2
    test -s "$baseline/independent/anchors.json"
    test -s "$window/read.json"
    mkdir "$site"
    mkdir "$site"/{work,state,sdk}
    cp -a "$baseline"/{build,sdk.json} "$site/work/"
    chown -R 10001:10001 "$site"/{work,state,sdk}
    ;;
  resume)
    test -s "$site/work/build/report.json"
    test -s "$site/work/bus_catalog.json" || test -s "$site/work/site.json"
    ;;
  verify)
    test -s "$site/work/site.json"
    test -s "$site/work/independent/run.json"
    ;;
  *) exit 2 ;;
esac
run_site_step() {
  local phase=$1 command=$2 network=none
  local -a mounts=(-v "$site/work:/work")
  case "$phase" in
    prepare) mounts+=(-v "$site/dist:/akg/dist") ;;
    directory) network=bridge
           mounts+=(-v "$seed:/private/instances.json:ro" -v "$site/state:/state") ;;
    scope) network=bridge
           mounts+=(-v "$seed:/private/instances.json:ro" -v "$site/state:/state" -v "$baseline:/baseline:ro") ;;
    reduce) mounts+=(-v "$baseline:/baseline:ro" -v "$window/read.json:/window/read.json:ro") ;;
    review) network=bridge ;;
    verify) ;;
    *) return 2 ;;
  esac
  docker run --rm --pull never --network "$network" --read-only --cap-drop ALL \
    --security-opt no-new-privileges --user 10001:10001 --tmpfs /tmp:exec,size=512m \
    -v "$PWD:/akg:ro" -v "$site/sdk:/sdk:ro" -v "$jdk:/jdk:ro" \
    "${mounts[@]}" -w /akg -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/akg:/akg/src \
    -e PYTHONUNBUFFERED=1 -e PATH=/jdk/bin:/opt/data-gateway/.venv/bin:/usr/local/bin:/usr/bin:/bin \
    --entrypoint /bin/sh "$image" -ec "$command"
}
if [[ "$mode" = portable ]]; then
  run_site_step directory 'python -m verification.national.site_capture'
  run_site_step scope 'python -m verification.national.site_portable scoped'
  run_site_step reduce 'python -m verification.national.site_portable prepare'
  run_site_step verify 'python -m verification.national.site_bus'
  run_site_step review 'python -m verification.national.site_review'
  run_site_step verify 'python -m verification.national.site_portable export'
  (cd "$site/work" && sha256sum snapshot.json reference.json >SHA256SUMS)
  exit 0
fi
if [[ "$mode" = fresh ]]; then
  run_site_step prepare 'python tools/build_field.py
    python -I dist/akg-scan.pyz /sdk/SDK.jar -o /work/sdk.json
    python -m verification.national.prepare_site'
  run_site_step directory 'python -m verification.national.site_bus_catalog'
fi
if [[ "$mode" != verify ]]; then
  if [[ ! -e "$site/work/site.json" ]]; then
    run_site_step review 'python -m verification.national.site_bus'
  fi
  run_site_step review 'python -m verification.national.site_review'
fi
run_site_step verify 'python -m verification.national.site_verify'
