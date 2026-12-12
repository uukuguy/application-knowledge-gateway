#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
export AKG_ENV="${1:?local-dev or dky3-dev}"
export AKG_IMAGE="${2:?image tag required}"
case "$AKG_ENV" in
  local-dev) export AKG_BIND=127.0.0.1 AKG_SUBNET="${AKG_SUBNET:-10.231.248.0/28}" ;;
  dky3-dev) export AKG_BIND="${AKG_BIND:-192.168.72.66}" AKG_SUBNET="${AKG_SUBNET:-10.231.248.16/28}" ;;
  *) exit 2 ;;
esac
export AKG_PORT="${AKG_PORT:-18789}"
export AKG_DIR="${AKG_DIR:-$HOME/.config/akg/$AKG_ENV}"
export AKG_UID="$(id -u)" AKG_GID="$(id -g)"
if [ "$AKG_UID" = 0 ]; then export AKG_UID=10001 AKG_GID=10001; fi
private="$AKG_DIR/private"
mkdir -p "$private" "$AKG_DIR/state"
if [ "$AKG_ENV" = dky3-dev ]; then
  if [ ! -e "$private/password" ]; then openssl rand -hex 24 > "$private/password"; fi
  if [ ! -e "$private/server.key" ] && [ ! -e "$private/server.crt" ]; then
    openssl req -x509 -newkey rsa:3072 -nodes -days 365 -subj "/CN=$AKG_BIND" \
      -addext "subjectAltName=IP:$AKG_BIND" -keyout "$private/server.key" -out "$private/server.crt" 2>/dev/null
  fi
  openssl x509 -in "$private/server.crt" -noout -fingerprint -sha256
fi
if [ "$(id -u)" = 0 ]; then
  chown -R "$AKG_UID:$AKG_GID" "$private" "$AKG_DIR/state"
fi
compose=(docker compose -f compose.yaml -p "akg-$AKG_ENV")
previous=$(cat "$AKG_DIR/current" 2>/dev/null || true)
start() {
  "${compose[@]}" up -d --no-build --pull never --force-recreate --wait --wait-timeout 60
}
if ! start; then
  if [ -n "$previous" ] && [ "$previous" != "$AKG_IMAGE" ]; then
    export AKG_IMAGE="$previous"
    start
  fi
  exit 1
fi
if [ -n "$previous" ] && [ "$previous" != "$AKG_IMAGE" ]; then
  echo "$previous" > "$AKG_DIR/previous"
fi
echo "$AKG_IMAGE" > "$AKG_DIR/current"
echo "$AKG_ENV $AKG_IMAGE $AKG_BIND:$AKG_PORT"
