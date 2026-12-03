#!/bin/sh
set -eu
ip -4 addr replace 169.254.252.2/30 dev direct0 scope link
ip -6 addr replace fe80::7076:2/64 dev direct0 nodad
for family in 4 6; do
    # This namespace has no uplink, including before the firewall is installed.
    test -z "$(ip -"$family" route show default)"
    ip -"$family" rule add priority 100 lookup main suppress_prefixlength 0
    ip -"$family" rule add priority 101 lookup 120
done
cat >/run/tinyproxy.conf <<EOF
User tinyproxy
Group tinyproxy
Port 8888
Listen $EGRESS_V4
Timeout 120
MaxClients 128
Allow $TAIL_PEER_V4
Allow $WEB_PEER_V4
DisableViaHeader Yes
LogLevel Error
PidFile "/tmp/tinyproxy.pid"
EOF
# Proxy name resolution must follow the selected path including blocked mode.
printf 'nameserver 127.0.0.1\noptions timeout:2 attempts:2\n' > /etc/resolv.conf
exec gateway egress
