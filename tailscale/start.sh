#!/bin/sh
set -eu

id gateway >/dev/null 2>&1 || adduser -D -u 1000 gateway

transit_if=$(
    ip -4 -o route get "$TRANSIT_GATEWAY" \
        | awk '{ for (i = 1; i <= NF; i++) if ($i == "dev") { print $(i + 1); exit } }'
)
test -n "$transit_if"

# Install the fallback before tailscaled can restore a previously approved exit route.
for family in -4 -6; do
    ip "$family" route replace blackhole default metric 4096 table 123
    if ! ip "$family" rule show | grep -q 'iif tailscale0 lookup 123'; then
        ip "$family" rule add priority 5000 iif tailscale0 lookup 123
    fi
done

ip route replace default via "$TRANSIT_GATEWAY" dev "$transit_if" table 123
ip -6 route replace default via "$TRANSIT_GATEWAY6" dev "$transit_if" table 123

# PeerAPI reads the first OS resolver. Docker's generated stub can bypass the VPN.
printf 'nameserver %s\n' "$TRANSIT_GATEWAY" > /etc/resolv.conf

exec /usr/local/bin/containerboot
