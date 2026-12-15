#!/usr/bin/env bash
# On the trial host only. stdin and stdout carry one scoped frame, never a shell command.
set -euo pipefail
umask 077
: "${AKG_TRIAL_SOURCE:?specify an independently verified source binding}"
sdk=/root/data-service/measure-data-service
container=akg-dky3-dev-workbench-1
sha256sum -c SHA256SUMS >&2
test ! -e result.txt
coproc SAMPLE { java -cp "pulse-Panel.jar:pulse-Reader.jar:pulse-Policy.jar:pulse-Analysis.jar:trial.jar:$sdk/measure-data-service.jar:$sdk/lib/fastjson-1.2.30.jar" trial.Trial live; }
pid=$SAMPLE_PID
exec 3<&"${SAMPLE[0]}" 4>&"${SAMPLE[1]}"
read -r method metric <&3
test "$method" = GeneratorDevMeasure && test "$metric" = 00002001 || exit 2
cat site_gateway.py gateway.py | docker exec -i -e AKG_TRIAL_SOURCE -e PULSE_METHOD="$method" -e PULSE_METRIC="$metric" "$container" python - >&4
cat <&3 > result.txt
wait "$pid"
docker exec -i "$container" python -c "$(cat verify_window.py)
import sys
verify(sys.stdin.read().splitlines())" < result.txt
