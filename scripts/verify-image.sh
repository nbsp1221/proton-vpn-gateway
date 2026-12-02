#!/usr/bin/env bash
set -euo pipefail

docker compose config --quiet
sh -n deploy/gluetun/start.sh
test -f deploy/tailscale/serve.json
test -f deploy/tailscale/resolv.conf

image=proton-vpn-gateway:ci
labels=()
if [[ -n ${GITHUB_REPOSITORY:-} && -n ${GITHUB_SHA:-} ]]; then
  labels+=(--label "org.opencontainers.image.source=https://github.com/$GITHUB_REPOSITORY")
  labels+=(--label "org.opencontainers.image.revision=$GITHUB_SHA")
fi
docker build --platform linux/amd64 "${labels[@]}" --tag "$image" .

container=$(docker run -d --network none \
  --tmpfs /state:uid=1000,gid=1000,mode=0700 \
  --tmpfs /profiles:uid=1000,gid=1000,mode=0700 \
  --tmpfs /session:uid=1000,gid=1000,mode=0700 \
  --tmpfs /run/user/1000:uid=1000,gid=1000,mode=0700 "$image")
trap 'docker rm -f "$container" >/dev/null' EXIT
docker exec -i "$container" python3 - < scripts/smoke-image.py
