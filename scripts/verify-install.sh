#!/usr/bin/env bash
set -euo pipefail

# The installer has only the release asset and the two images in its Docker cache.
temp=$(mktemp -d -t gateway-install-XXXXXXXXXX)
project=$(basename "$temp" | tr '[:upper:]' '[:lower:]')
cp compose.yaml "$temp/compose.yaml"
cd "$temp"
export COMPOSE_PROJECT_NAME=$project

cleanup() {
  docker compose down --volumes --remove-orphans
  rm -rf "$temp"
}
trap cleanup EXIT

docker compose up -d --no-build --pull never

base="http://127.0.0.1:${CONSOLE_PORT:-9180}"
proxy="http://127.0.0.1:${PROXY_PORT:-8888}"

curl --silent --show-error --fail --retry 30 --retry-all-errors --retry-delay 1 \
  "$base/" -o console.html
grep -q '<div id="root"' console.html

curl -fsS -c cookies "$base/api/session" > session.json
jq -e '.phase == "locked"' session.json >/dev/null

csrf=$(awk -v cookie="$(jq -er .csrf_cookie session.json)" '$6 == cookie {print $7}' cookies)
test -n "$csrf"

headers=(
  -b cookies
  -c cookies
  -H "Origin: $base"
  -H "x-csrftoken: $csrf"
  -H 'Content-Type: application/json'
)

docker compose exec -T console gateway access \
  | tail -1 \
  | jq -Rs '{token:rtrimstr("\n")}' \
  | curl -fsS "${headers[@]}" -d @- "$base/api/session/login" \
  | jq -e '.unlocked' >/dev/null

curl -fsS --retry 15 --retry-all-errors --retry-delay 1 -b cookies "$base/api/gateway" > gateway.json
jq -e '.phase == "blocked" and .policy.proxy == false' gateway.json >/dev/null

if curl -fsS --noproxy '' --proxy "$proxy" --max-time 3 https://1.1.1.1 -o /dev/null; then
  echo "An unconfigured gateway forwarded a proxy request" >&2
  exit 1
fi

jq '.policy + { mode: "off", block_off: false, proxy: true }' gateway.json \
  | curl -fsS "${headers[@]}" -d @- "$base/api/gateway" \
  | jq -e '.phase == "direct"' >/dev/null

curl -fsS --noproxy '' --proxy "$proxy" --max-time 10 https://1.1.1.1 -o /dev/null

# Check a private destination that answers directly from the gateway namespace.
console_ip=$(docker compose exec -T gateway getent ahostsv4 console | awk 'NR == 1 { print $1 }')
test -n "$console_ip"
private_target="http://$console_ip:8080/api/session"
host_header='Host: 127.0.0.1:8080'
docker compose exec -T gateway curl -fsS --noproxy '*' -H "$host_header" --max-time 3 "$private_target" -o /dev/null
if curl -fsS --noproxy '' --proxytunnel --proxy "$proxy" -H "$host_header" --max-time 3 "$private_target" -o /dev/null; then
  echo "Direct proxy reached a private destination behind the gateway" >&2
  exit 1
fi

# Verify the CLI and traffic work while the console is stopped.
docker compose stop console
docker compose exec -T gateway gateway status | jq -e '.phase == "direct" and .policy.proxy' >/dev/null
curl -fsS --noproxy '' --proxy "$proxy" --max-time 10 https://1.1.1.1 -o /dev/null

# Verify an off-subnet IPv4 HTTPS request traverses the transit bridge from tailscale through gateway.
docker compose exec -T tailscale sh -eu -c '
  transit_if=$(ip -4 -o route get "$TRANSIT_GATEWAY" | awk "{ for (i = 1; i <= NF; i++) if (\$i == \"dev\") { print \$(i + 1); exit } }")
  ip route replace 1.1.1.1/32 via "$TRANSIT_GATEWAY" dev "$transit_if"
  trap "ip route del 1.1.1.1/32 >/dev/null 2>&1 || true" EXIT
  wget -Y off -q -T 10 --spider https://1.1.1.1
'

docker compose exec -T tailscale tailscale status --json \
  | jq -e '.BackendState == "NeedsLogin"' >/dev/null
