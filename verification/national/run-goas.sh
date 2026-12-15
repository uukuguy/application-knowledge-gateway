#!/usr/bin/env bash
# Fixed GOAS, on the trial host. Actual SDK contracts, only the confirmed units route.
set -euo pipefail
umask 077
case "${1:-}" in
  --replay) ;;
  --fetch) : "${AKG_TRIAL_SOURCE:?provide the verified source binding}" ;;
  *) echo 'use --replay or --fetch' >&2; exit 2 ;;
esac
sdk=/root/data-service/measure-data-service
container=akg-dky3-dev-workbench-1
sha256sum --status -c SHA256SUMS
cp="goas-common.jar:goas-repository.jar:goas-service.jar:goas-domain.jar:goas-web.jar:adapter.jar"
coproc SAMPLE { java -cp "$cp:$sdk/measure-data-service.jar:$sdk/lib/fastjson-1.2.30.jar" trial.GoasBus; }
pid=$SAMPLE_PID
exec 3<&"${SAMPLE[0]}" 4>&"${SAMPLE[1]}"
read -r method source <&3
test "$method" = GeneratorDevMeasure && test "$source" = units || exit 2
if [ "$1" = --fetch ]; then
  cat site_gateway.py gateway.py | docker exec -i -e AKG_TRIAL_SOURCE -e GOAS_SOURCE="$source" -e GOAS_METHOD="$method" "$container" python -
fi
docker exec -i "$container" python - <goas_rows.py >&4
exec 4>&-
cat <&3
wait "$pid"
