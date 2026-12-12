#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
envname="${1:?local-dev or dky3-dev}"
case "$envname" in
  local-dev) platform=linux/$(docker version --format '{{.Server.Arch}}') ;;
  dky3-dev) platform=linux/amd64 ;;
  *) exit 2 ;;
esac
revision=$(git rev-parse --short HEAD)
if [ -n "$(git status --porcelain -- deploy src/akg verification workbench .dockerignore)" ]; then
  revision="$revision-dirty"
fi
release="$revision-$(date -u +%Y%m%d%H%M%S)"
image="akg-workbench:$envname-$release"
docker build --platform "$platform" -f deploy/Dockerfile --build-arg RELEASE="$release" -t "$image" .
if [ "$envname" = local-dev ]; then
  bash deploy/start.sh local-dev "$image"
else
  bundle="dist/akg-dky3-dev-$release"
  mkdir -p "$bundle"
  cp deploy/{start.sh,install.sh,compose.yaml,import_capstone.py} "$bundle/"
  echo "$image" > "$bundle/image.tag"
  docker save "$image" | gzip -1 > "$bundle/image.tar.gz"
  (cd "$bundle" && shasum -a 256 image.tag image.tar.gz *.sh *.yaml *.py > SHA256SUMS)
  echo "$bundle" > dist/dky3-dev.latest
  echo "$bundle"
fi
