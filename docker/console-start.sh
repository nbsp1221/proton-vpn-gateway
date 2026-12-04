#!/bin/sh
set -eu
umask 077

# Guard the forwarding path before opening the console or restoring a saved profile.
nft -f - <<'EOF'
destroy table inet gateway
table inet gateway {
    chain input {
        type filter hook input priority filter; policy accept;
        iifname != "lo" tcp dport 8888 drop
        iifname "transit0" meta l4proto { udp, tcp } th dport 53 drop
    }

    chain forward {
        type filter hook forward priority filter; policy drop;
    }
}
EOF

for family in -4 -6; do
    ip "$family" route replace blackhole default metric 4096 table 124
    if ! ip "$family" rule show | grep -q 'iif transit0 lookup 124'; then
        ip "$family" rule add priority 5001 iif transit0 lookup 124
    fi
done

ip -6 route replace fd7a:115c:a1e0::/48 via "$TRANSIT_EXIT6" dev transit0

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
