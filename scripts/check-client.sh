#!/bin/sh
# Run on one client using the exit node, or pass a proxy URL on a second client.
set -eu
case "$#" in
    0) set -- --noproxy '*' ;;
    1) set -- --noproxy '' --proxy "$1" ;;
    *) echo "usage: $0 [http://tailnet-node:8888]" >&2; exit 2 ;;
esac
for target in '1.1.1.1' '[2606:4700:4700::1111]'; do
    trace=$(curl --fail --silent --show-error --max-time 10 "$@" "https://$target/cdn-cgi/trace")
    address=$(printf '%s\n' "$trace" | sed -n 's/^ip=//p')
    test -n "$address"
    printf '%s\n' "$address"
done
