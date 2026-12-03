# Verify your gateway

Use this optional end-to-end check after gateway setup. Two independent clients let you verify the exit node and app proxy separately. Run the commands from a checkout with `sh` and `curl`. Each command makes an HTTPS request to Cloudflare over IPv4 and another over IPv6, then prints the public addresses Cloudflare sees.

## Check both entry points

1. On the first client, select the gateway as the Tailscale exit node. Run `sh scripts/check-client.sh`. The script bypasses any HTTP proxy set in the environment.
2. On the second client, disable its exit node. Run `sh scripts/check-client.sh http://proton-exit:8888`, substituting your node name or Tailscale IP.
3. Compare both pairs with the verified IPv4 and IPv6 addresses in the console. Choose another server, select **Apply route**, wait for verification, and repeat on both clients. Choose servers with distinct exits to observe an address change.

## Exercise failure and recovery

Use a disposable gateway for fault injection. Keep a separate management path to the Docker host. Run fresh requests from both clients at each stage.

| Scenario | What to check |
| --- | --- |
| Current endpoint becomes unreachable | In Automatic mode with two distinct eligible entry IPs in the same country, both clients recover on the replacement and match the console. A pinned server stays pinned. |
| All endpoints become unreachable | Both clients' numeric HTTPS checks fail. A fresh DNS query from the exit-node client using the gateway resolver also fails. Restore connectivity and verify both paths. |
| DNS upstream is unavailable | Uncached lookups through the gateway resolver fail. Numeric HTTPS can still succeed through the VPN. Repeat after restoring the resolver. |
| A manual switch fails verification | The console reports the switch failure and rollback outcome. If the previous route verifies, both clients should match it again. |
| Containers restart with VPN enabled | Stop the web service and check both data paths. Restart it. Stop Gluetun and confirm both paths are blocked. Recreate the stack with its original volumes and verify the committed route and Tailscale identity. |
| Gluetun stops while VPN is explicitly off | With blocking disabled, confirm both paths still use the host uplink. With **Block internet when VPN is off** enabled, confirm both paths stay blocked. |
| Cold boot with a reachable Proton endpoint | Power off a disposable Linux VM with the enrolled stack running. Start it with the same disks. Confirm a new kernel boot ID, automatic container startup, the same tailnet identity and both verified exit addresses from both clients. |
| Cold boot with Proton unreachable | Before Docker starts, block UDP to all eligible Proton endpoints in the VM's forwarding path. Verify that the block records handshake attempts. Test peer reachability separately from uncached DNS and numeric IPv4/IPv6 HTTPS. Both internet entry points must fail closed. Remove the block and repeat the checks without re-enrolling or restarting the stack. |

For dual-stack routing, include a Linux Docker host with the iptables backend and `net.bridge.bridge-nf-call-iptables=1`. Before the first route is verified, check that neither client can use the internet. While the controller tests a new candidate, the controller must be able to probe its proxy while forwarded traffic and the client proxy remain blocked.

Stop the egress service and restart the console. The console should serve its health endpoint and report egress unavailable. Restart egress and verify automatic recovery. In direct mode, separately stop the proxy and DNS processes inside the egress container and check that reconciliation restores each listener while the other stays up.

Repeat the client probes after explicitly turning the VPN off. Both clients must match the host's ordinary exit for every address family supported by that uplink. Enable blocking when off and check that neither client can use the internet. Verify peer connectivity separately. Keep a TCP stream open on each client while switching from direct access to Proton. Check both IP families on the ordinary uplink for late packets from those connections. Repeat cold boots with direct access saved and with a malformed power policy. Only an explicit saved off selection with blocking disabled permits direct traffic.

For a leak check, capture the gateway's Docker uplink during the transition. Distinguish encrypted WireGuard transport and local control traffic from direct external connections and inspect the capture's dropped-packet count. A client timeout alone cannot establish that no packets escaped. Keep captures, logs and observed addresses private.
