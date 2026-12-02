# Operating the gateway

## Settings

Set overrides in `.env` beside `compose.yaml` and recreate the affected services with `docker compose up -d`.

| Variable | Default | Effect |
| --- | --- | --- |
| `TS_HOSTNAME` | `proton-exit` | Name advertised to your tailnet. |
| `TS_UDP_PORT` | `41642` | UDP port on the host and in Tailscale for encrypted peer connections. Choose a free port if you run several nodes. |
| `TRANSIT_IPV4_PREFIX` | `172.30.248` | First three octets of the private transit bridge's IPv4 subnet (`.0/28`). |
| `TRANSIT_IPV6_PREFIX` | `fd48:7076:6700:1` | Four hextets of the transit bridge's IPv6 ULA prefix (`::/64`). |
| `UI_BIND` / `UI_PORT` | `127.0.0.1` / `9180` | Published address and port for the console. Browser sign-in requires HTTPS or a loopback origin. |
| `REFRESH_INTERVAL` | `5m` | Interval between catalog refreshes. Minimum `1m`. |
| `GATEWAY_IMAGE` | `ghcr.io/nbsp1221/proton-vpn-gateway:latest` | Web controller image. Set a digest to pin a build. |

## Server selection and recovery

The controller obtains account-eligible servers and load reports through Proton's Linux library. Candidates must be enabled and support IPv6. Secure Core and Tor entries are excluded. Paid accounts select from their eligible paid servers.

In Automatic mode the controller prefers the least-loaded eligible server in the selected country. While the current server remains healthy, eligible and more than 24 hours from credential expiry, switching for load requires a **15 percentage-point improvement** and **10 minutes since the last switch**.

Health checks send IPv4 and IPv6 HTTPS requests through the proxy to Cloudflare's numeric trace endpoints. The controller pauses 20 seconds between cycles. Two failed checks trigger same-country failover to a different entry IP in Automatic mode. Failed endpoints have a three-minute cooldown. Repeated unsuccessful attempts back off from 30 seconds to 10 minutes. In Pinned mode the controller waits for the selected server to recover.

Several logical Proton servers can share one entry IP. Losing that endpoint can leave a country without a usable alternate. Tailscale connects to peers over the ordinary uplink. Internet traffic forwarded from peers crosses a private bridge to Gluetun, which also provides the app proxy and gateway DNS. The routing policy and firewall block direct internet fallback. A working peer connection alone does not indicate that the VPN is healthy. The host's loopback console remains a separate management path.

A route change is committed after dual-stack verification. If verification fails, the controller attempts to restore and verify the previous route. Check the console for the rollback result. Cloudflare availability can affect the health signal.

## Access and persistent data

Run `docker compose exec web gateway admin-token` on the host to retrieve the console token. Browser sessions last up to 12 hours. Restarting the web service invalidates them. To renew Proton credentials, open **Settings → Proton VPN → Reconnect account** and authenticate the same account.

Keep the Compose project name and these named volumes across upgrades:

- `controller` stores the console token, Gluetun API key, policy, catalog and Proton key material.
- `profiles` stores the active WireGuard profile and Gluetun API credentials.
- `proton-session` holds the Proton login session.
- `tailscale-state` holds the node identity.

Protect backups like credentials. Removing volumes with `docker compose down -v` destroys this installation's saved identity and credentials. Keep unrelated containers off the project bridge because they can reach its HTTP proxy.

## Upgrades

Use the Compose files and mounted configuration from the revision you are deploying. Preserve your local `.env` and volumes. Pull and apply the selected images on the host:

```sh
docker compose pull
docker compose up -d --no-build
```

After changing Gluetun versions, repeat the [failure checks](verification.md). The uplink firewall relies on its WireGuard routing mark.

When migrating from a shared Gluetun network namespace, update Docker and Compose to the versions in the README and check the port and subnet settings before recreating the stack. Keep the project name and volumes to retain the approved Tailscale identity. To change transit subnets on an existing deployment, run `docker compose down` to release the old networks before bringing it back up.

For the development server, source layout and test commands, see [Contributing](../CONTRIBUTING.md).
