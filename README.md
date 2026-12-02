# Proton VPN Gateway

Route a whole device or a single app through Proton VPN. Select the gateway as a **Tailscale exit node**, or point an app at its **HTTP proxy**. Both use the same WireGuard tunnel. Choose a country in the web console and let the gateway select a server by Proton's reported load, or pin one yourself.

[Quick start](#quick-start) · [Choose a route](#choose-a-route) · [Operations](docs/operations.md) · [Verify your gateway](docs/verification.md)

```mermaid
flowchart LR
    Device["Device using the exit node"] --> TS["Tailscale exit node"]
    App["App using the HTTP proxy"] -->|tailnet TCP 8888| TS
    TS -->|private bridge| Proxy["HTTP proxy in Gluetun"]
    TS -->|forwarded IP packets| WG["Gluetun · WireGuard"]
    Proxy --> WG
    UI["Web console"] -.->|selects the server| WG
    WG --> Proton["Selected Proton VPN server"] --> Internet
```

## Quick start

Use Linux with Docker Engine 28 or later, Compose v2.36 or later, kernel WireGuard, `/dev/net/tun`, and IPv4 and IPv6 policy routing and nftables support. The stack creates dual-stack Docker bridges and publishes UDP 41642 for Tailscale peer connections. Choose unused [transit subnets and a UDP port](docs/operations.md#settings) if the defaults overlap your network. You also need a Proton VPN account with an eligible dual-stack server and a tailnet where you can register a device and approve exit routes.

### 1. Start the console

Run these commands on the Docker host. Keep the checkout together because Compose mounts the gateway startup script and Tailscale configuration from it.

```sh
git clone https://github.com/nbsp1221/proton-vpn-gateway.git
cd proton-vpn-gateway
docker compose pull
docker compose up -d --no-build web
docker compose exec web gateway admin-token
```

Open `http://127.0.0.1:9180` and enter the generated **console access token**. If the host is remote, run this command on your own computer first. Replace `user@linux-host` with your SSH destination and keep the SSH session open.

```sh
ssh -N -L 9180:127.0.0.1:9180 user@linux-host
```

### 2. Connect Proton VPN

Open **Settings → Proton VPN → Connect account**. Enter your Proton credentials, your authenticator code if enabled, and an initial country. These credentials authorize server discovery and WireGuard setup. The console access token belongs to your gateway installation.

### 3. Register the exit node

After Proton setup finishes, start the network services and read the Tailscale sign-in link on the host.

```sh
docker compose up -d --no-build
docker compose logs tailscale
```

Open the link, join your tailnet, and approve the exit node in the Tailscale admin console. Limit exit-node use and access to TCP 8888 to the intended clients. The HTTP proxy relies on your tailnet access controls. [Tailscale exit-node setup](https://tailscale.com/kb/1103/exit-nodes)

## Choose a route

| To route… | On the client |
| --- | --- |
| A device | Select **proton-exit** in Tailscale's exit-node menu. |
| One app | Leave the device's exit node off and set the app's HTTP proxy to `http://proton-exit:8888`. Use the node's Tailscale IP if MagicDNS is disabled. |

Choose **Exit country**, select **Automatic** or **Pinned**, then **Apply route**. Both paths follow the verified route. Switching can interrupt open connections. The gauge shows Proton's reported server load as a percentage. Throughput and latency depend on the client and route.

Compare the console's IPv4 and IPv6 addresses with both client paths to verify the result. [Client verification](docs/verification.md)

## Configuration and updates

Copy `.env.example` to `.env` before startup to change the node name, console port or refresh interval. Choose a distinct `TS_HOSTNAME` if your tailnet already has a node called `proton-exit`. The console binds to loopback by default. Use an SSH forward or HTTPS for remote browser access.

The web image is `ghcr.io/nbsp1221/proton-vpn-gateway`. Gluetun and Tailscale use upstream images pinned in [compose.yaml](compose.yaml). See [the operations guide](docs/operations.md) for updates, failover and backups.

## Development

See [Contributing](CONTRIBUTING.md) for the source layout, local development setup and build checks.

## License

[GPL-3.0-only](LICENSE). This is an independent project. [Third-party notices](THIRD_PARTY.md)
