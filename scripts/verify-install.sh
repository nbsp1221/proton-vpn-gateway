#!/usr/bin/env bash
set -euo pipefail

source_dir=$(pwd)
install_dir=$(mktemp -d)
export COMPOSE_PROJECT_NAME="gateway-install-${install_dir##*.}"
COMPOSE_PROJECT_NAME=${COMPOSE_PROJECT_NAME,,}
cp compose.yaml "$install_dir/"
cd "$install_dir"
cleanup() {
  docker compose down --volumes --remove-orphans
  rm -f compose.yaml
  rmdir "$install_dir"
}
trap cleanup EXIT
docker compose up -d --no-build

# Inline configs must arrive unchanged, including shell variable expansions.
for service in gluetun tailscale; do
  docker compose exec -T "$service" cat /opt/gateway/start.sh |
    cmp - "$source_dir/deploy/$service/start.sh"
done
docker compose exec -T gluetun cat /iptables/post-rules.txt |
  cmp - "$source_dir/deploy/gluetun/post-rules.txt"
docker compose exec -T web python3 - < "$source_dir/scripts/smoke-image.py"
# A recreate must keep the operator token in its named volume.
identity=$(docker compose exec -T web gateway admin-token | sha256sum)
docker compose up -d --no-build --force-recreate web
docker compose exec -T web python3 - < "$source_dir/scripts/smoke-image.py"
test "$(docker compose exec -T web gateway admin-token | sha256sum)" = "$identity"
