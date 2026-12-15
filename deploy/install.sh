#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
sha256sum -c SHA256SUMS
docker load -i image.tar.gz
export AKG_DIR="${AKG_DIR:-/data/akg-dky3-dev/runtime}"
# Initial import stays on the intranet machine. Never borrow another lane's credentials.
private="$AKG_DIR/private"
if [ ! -e "$private/instances.json" ] && [ ! -e "$private/connection.json" ]; then
  source_dir="${AKG_GATEWAY_DIR:-}"
  if [ -z "$source_dir" ]; then
    pi=$(docker ps -q --filter label=com.docker.compose.project=capstone-dky3-dev \
      --filter label=com.docker.compose.service=general-pi)
    if [ -z "$pi" ]; then
      pi=$(docker ps -q --filter label=com.docker.compose.project=capstone-dky3-dev-5176 \
        --filter label=com.docker.compose.service=general-pi)
    fi
    if [ -n "$pi" ]; then
      source_dir=$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/run/capstone-private/data-gateway"}}{{.Source}}{{end}}{{end}}' "$pi")
    fi
  fi
  if [ -n "$source_dir" ]; then
    if command -v python3 >/dev/null; then
      python3 import_capstone.py "$private" --gateway-dir "$source_dir"
    else
      mkdir -p -m 700 "$private"
      docker run --rm --network none --read-only --user 0:0 --cap-drop ALL --pull never --entrypoint python \
        -v "$PWD/import_capstone.py:/import.py:ro" -v "$source_dir:/seed:ro" -v "$private:/dest" \
        "$(cat image.tag)" /import.py /dest --gateway-dir /seed
    fi
  else
    echo 'No dky3-dev gateway seeds found. Gateway credentials are not configured.' >&2
  fi
fi
bash start.sh dky3-dev "$(cat image.tag)"
