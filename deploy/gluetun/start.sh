#!/bin/sh
set -eu
if [ ! -s /profiles/wg0.conf ] || [ ! -s /profiles/control.toml ]; then
    echo "Waiting for the first VPN profile. Connect Proton VPN in the web console."
    while [ ! -s /profiles/wg0.conf ] || [ ! -s /profiles/control.toml ]; do sleep 1; done
fi
mkdir -p /gluetun/wireguard /gluetun/auth
ln -sf /profiles/wg0.conf /gluetun/wireguard/wg0.conf
# Older versions wrote exactly this two-route gateway role to the profile volume.
awk -v legacy='routes = ["PUT /v1/vpn/settings", "GET /v1/vpn/status"]' '
    gateway && $0 == legacy { sub(/]$/, ", \"PUT /v1/vpn/status\"]") }
    { gateway = ($0 == "name = \"gateway\""); print }
' /profiles/control.toml > /gluetun/auth/config.toml.new
mv -f /gluetun/auth/config.toml.new /gluetun/auth/config.toml

# Gluetun accepts RELATED/ESTABLISHED output. A route change can otherwise send
# the last segment of an old flow directly through Docker's uplink.
uplink=$(ip -4 route show default | awk 'NR == 1 { print $5 }')
test -n "$uplink"
for tool in iptables ip6tables; do
    chain=PVG_UPLINK
    if [ "$tool" = iptables ]; then
        family=4
        peer=$TRANSIT_PEER_V4
    else
        family=6
        peer=$TRANSIT_PEER_V6
    fi
    # Keep the return path on the private link even while Gluetun updates routes.
    ip -"$family" rule add priority 80 to "$peer" lookup main
    "$tool" -t mangle -A FORWARD -i transit0 ! -o tun0 -j DROP
    "$tool" -t nat -A POSTROUTING -s "$peer" -o tun0 -j MASQUERADE
    # Replace our chain in one transaction. An interrupted start cannot leave
    # a partial permit list attached on the next container start.
    attach=""
    if ! "$tool" -t mangle -C POSTROUTING -o "$uplink" -j "$chain" 2>/dev/null; then
        attach="-I POSTROUTING 1 -o $uplink -j $chain"
    fi
    {
        echo '*mangle'
        echo ":$chain - [0:0]"
        echo "-F $chain"
        if [ "$tool" = iptables ]; then
            echo "-A $chain -p udp --dport 51820 -m mark --mark 51820 -j RETURN"
        else
            for kind in neighbor-solicitation neighbor-advertisement; do
                echo "-A $chain -p ipv6-icmp --icmpv6-type $kind -m hl --hl-eq 255 -j RETURN"
            done
        fi
        echo "-A $chain -p tcp -m multiport --sports 8000,8888 -m conntrack --ctdir REPLY --ctstate ESTABLISHED -j RETURN"
        echo "-A $chain -j DROP"
        if [ -n "$attach" ]; then echo "$attach"; fi
        echo COMMIT
    } | "${tool}-restore" --noflush
done
exec /gluetun-entrypoint
