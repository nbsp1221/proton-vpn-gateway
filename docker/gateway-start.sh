#!/bin/sh
set -eu
umask 077

transit_if=$(ip -4 -o addr show to "${TRANSIT_GATEWAY}/32" | awk 'NR == 1 { print $2 }')
test -n "$transit_if"
export TRANSIT_INTERFACE="$transit_if"

# Guard the forwarding path before starting the control API or restoring a saved profile.
/opt/venv/bin/python -m proton_vpn_gateway.firewall

ip -6 route replace fd7a:115c:a1e0::/48 via "$TRANSIT_EXIT6" dev "$transit_if"
install -d -m 0700 -o gateway -g gateway /run/gateway

exec setpriv \
    --reuid=gateway \
    --regid=gateway \
    --init-groups \
    --inh-caps=+net_admin \
    --ambient-caps=+net_admin \
    /opt/venv/bin/uvicorn proton_vpn_gateway.control:app \
    --uds /run/gateway/control.sock \
    --no-access-log
