#!/bin/sh
set -eu

# Docker owns /etc/resolv.conf on a bridge. Send exit-node DNS to the
# egress resolver so DNS follows the same policy as forwarded traffic.
printf 'nameserver %s\noptions timeout:2 attempts:2\n' "$TRANSIT_GATEWAY_V4" > /etc/resolv.conf

# Only packets decrypted from peers can enter through tailscale0. Install both
# the routing policy and its fallback before containerboot accepts any peer.
ip -4 addr replace 169.254.252.1/30 dev direct0 scope link
ip -6 addr replace fe80::7076:1/64 dev direct0 nodad
for family in 4 6; do
    if [ "$family" = 4 ]; then
        gateway=$TRANSIT_GATEWAY_V4
        fw=iptables-nft
        private="0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16 172.16.0.0/12 192.168.0.0/16 224.0.0.0/4"
    else
        gateway=$TRANSIT_GATEWAY_V6
        fw=ip6tables-nft
        private="fc00::/7 fe80::/10 ff00::/8"
    fi
    ip -"$family" rule add priority 5101 iif tailscale0 prohibit
    ip -"$family" route replace default via "$gateway" dev transit0 table 120
    for prefix in $private; do
        ip -"$family" route replace prohibit "$prefix" table 120
    done
    ip -"$family" rule add priority 5100 iif tailscale0 lookup 120
    "$fw" -t mangle -A FORWARD -i tailscale0 ! -o transit0 -j DROP
    "$fw" -t nat -A POSTROUTING -o transit0 -j MASQUERADE
    # The isolated egress switch selects this next hop only for explicit off.
    subnet=$(ip -"$family" -o addr show dev direct0 scope global | awk 'NR == 1 {print $4}')
    test -n "$subnet"
    "$fw" -t mangle -A FORWARD -i transit0 -o eth0 -j DROP
    "$fw" -t nat -A POSTROUTING -s "$subnet" -o eth0 -j MASQUERADE
done
exec /usr/local/bin/containerboot
