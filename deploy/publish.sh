#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
bundle=$(cat dist/dky3-dev.latest)
target="${AKG_SSH_TARGET:-root@192.168.72.66}"
dest="/data/akg-dky3-dev/releases/$(basename "$bundle")"
ssh -o BatchMode=yes -o ConnectTimeout=6 "$target" "mkdir -p '$dest'"
tar -C "$bundle" -cf - SHA256SUMS image.tag image.tar.gz start.sh install.sh compose.yaml import_capstone.py |
  ssh -o BatchMode=yes "$target" "cd '$dest' && tar --no-same-owner -xf - && bash install.sh"
