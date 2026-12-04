#!/bin/sh
set -eu
umask 077

transit_if=$(ip -4 -o addr show to "${TRANSIT_GATEWAY}/32" | awk 'NR == 1 { print $2 }')
test -n "$transit_if"
export TRANSIT_INTERFACE="$transit_if"

# Guard the forwarding path before opening the console or restoring a saved profile.
# Use add+delete instead of destroy so Linux 5.15 and 6.1 LTS kernels are supported.
nft -f - <<EOF
add table inet gateway
delete table inet gateway
table inet gateway {
    chain input {
        type filter hook input priority filter; policy accept;
        iifname != "lo" tcp dport 8888 drop
        iifname "${transit_if}" meta l4proto { udp, tcp } th dport 53 drop
    }

    chain forward {
        type filter hook forward priority filter; policy drop;
    }
}
EOF

for family in -4 -6; do
    ip "$family" route replace blackhole default metric 4096 table 124
    if ! ip "$family" rule show | grep -q "iif ${transit_if} lookup 124"; then
        ip "$family" rule add priority 5001 iif "$transit_if" lookup 124
    fi
done

ip -6 route replace fd7a:115c:a1e0::/48 via "$TRANSIT_EXIT6" dev "$transit_if"

exec setpriv \
    --reuid=gateway \
    --regid=gateway \
    --init-groups \
    --inh-caps=+net_admin \
    --ambient-caps=+net_admin \
    /opt/venv/bin/uvicorn proton_vpn_gateway.app:app \
    --host 0.0.0.0 \
    --port 8080 \
    --no-access-log
