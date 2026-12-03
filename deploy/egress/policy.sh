#!/bin/sh
set -eu
mode=${1:?}
ready() {
    ss -H -lnt | grep -q "$EGRESS_V4:8888 " &&
        ss -H -lnu | grep -q "$EGRESS_V4:53 "
}

start_services() {
    if ! ss -H -lnu | grep -q "$EGRESS_V4:53 "; then
        dnsmasq --keep-in-foreground --no-resolv --no-hosts --bind-interfaces \
            --listen-address="127.0.0.1,$EGRESS_V4" --server=9.9.9.9 --server=1.1.1.1 --pid-file= &
        echo $! > /run/dnsmasq.gateway.pid
    fi
    if ! ss -H -lnt | grep -q "$EGRESS_V4:8888 "; then
        tinyproxy -d -c /run/tinyproxy.conf >/dev/null 2>&1 &
        echo $! > /run/tinyproxy.gateway.pid
    fi
    for attempt in $(seq 1 40); do
        ready && return 0
        sleep 0.05
    done
    return 1
}

case "$mode" in
    ready) ready; exit ;;
    repair) start_services; exit ;;
    admit) nft flush chain inet gateway admission; exit ;;
    blocked|checking|direct) ;;
    *) exit 2 ;;
esac

# Close the packet path in one transaction before changing routes or flushing
# existing TCP mappings. Only neighbor discovery and local services stay up.
nft -f - <<NFT
add table inet gateway
delete table inet gateway
table inet gateway {
 chain forward { type filter hook forward priority -110; policy drop; }
 chain output {
  type filter hook output priority -110; policy drop;
  oifname "lo" ct direction reply accept
  oifname "lo" ip daddr 127.0.0.1 udp dport 53 accept
  oifname "lo" ip daddr 127.0.0.1 tcp dport 53 accept
  icmpv6 type { nd-neighbor-advert, nd-neighbor-solicit } ip6 hoplimit 255 accept
  oifname "transit0" ip daddr { $TAIL_PEER_V4, $WEB_PEER_V4 } ct direction reply accept
 }
}
NFT
# These processes own the external proxy connections and DNS cache.
for service in tinyproxy dnsmasq; do
    if [ -s "/run/$service.gateway.pid" ]; then
        pid=$(cat "/run/$service.gateway.pid")
        if [ "$(cat "/proc/$pid/comm" 2>/dev/null || true)" = "$service" ]; then
            kill -TERM "$pid" 2>/dev/null || true
            for wait in 1 2 3 4 5 6 7 8 9 10; do
                kill -0 "$pid" 2>/dev/null || break
                sleep 0.1
            done
            kill -KILL "$pid" 2>/dev/null || true
        fi
        rm -f "/run/$service.gateway.pid"
    fi
done
conntrack -F >/dev/null 2>&1
[ "$mode" != blocked ] || exit 0
if [ "$mode" = checking ]; then
    path=transit0
    hop4=$VPN_GATEWAY_V4
    hop6=$VPN_GATEWAY_V6
else
    path=direct0
    hop4=169.254.252.1
    hop6=fe80::7076:1
fi
ip -4 route replace table 120 default via "$hop4" dev "$path"
ip -6 route replace table 120 default via "$hop6" dev "$path"
# During verification only the controller can use the candidate proxy. Match
# the peer's translated addresses before local delivery and IP forwarding.
if [ "$mode" = checking ]; then
    nft -f - <<NFT
add chain inet gateway admission { type filter hook prerouting priority -150; policy accept; }
add rule inet gateway admission iifname "transit0" ip saddr $TAIL_PEER_V4 drop
add rule inet gateway admission iifname "transit0" ip6 saddr $TAIL_PEER_V6 meta l4proto != ipv6-icmp drop
add rule inet gateway admission iifname "transit0" ip6 saddr $TAIL_PEER_V6 icmpv6 type != { nd-neighbor-advert, nd-neighbor-solicit } drop
NFT
fi
# Local addresses are never public exit destinations, including when a proxy
# client supplies an IP literal. Only DNS and proxy replies go back to peers.
nft -f - <<NFT
add chain inet gateway public
add rule inet gateway public ip daddr { 0.0.0.0/8, 10.0.0.0/8, 100.64.0.0/10, 127.0.0.0/8, 169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16, 224.0.0.0/4, 240.0.0.0/4 } drop
add rule inet gateway public ip6 daddr { ::/96, ::ffff:0:0/96, fc00::/7, fe80::/10, ff00::/8 } drop
add rule inet gateway public oifname "$path" accept
add rule inet gateway forward ct direction reply ct state established,related oifname "transit0" ip daddr $TAIL_PEER_V4 accept
add rule inet gateway forward ct direction reply ct state established,related oifname "transit0" ip6 daddr $TAIL_PEER_V6 accept
add rule inet gateway forward iifname "transit0" ip saddr $TAIL_PEER_V4 jump public
add rule inet gateway forward iifname "transit0" ip6 saddr $TAIL_PEER_V6 jump public
add rule inet gateway output jump public
add chain inet gateway nat { type nat hook postrouting priority srcnat; policy accept; }
add rule inet gateway nat oifname "$path" ct direction original masquerade
NFT
start_services
