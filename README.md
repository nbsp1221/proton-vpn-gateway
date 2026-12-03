# Proton VPN Gateway

Route a whole device or a single app through Proton VPN. Select the gateway as a **Tailscale exit node**, or point an app at its **HTTP proxy**. Both use the same WireGuard tunnel. Choose a country in the web console and let the gateway select a server by Proton's reported load, or pin one yourself.

[Quick start](#quick-start) · [Choose a route](#choose-a-route) · [Operations](docs/operations.md) · [Verify your gateway](docs/verification.md)

## Quick start

Use a Linux/amd64 host with Docker Engine 28 or later, Compose v2.36 or later, kernel WireGuard, `/dev/net/tun`, and macvlan, IPv4 and IPv6 policy routing, and nftables support. The stack creates dual-stack Docker networks and publishes UDP 41642 for Tailscale peer connections. Choose unused [transit subnets and a UDP port](docs/operations.md#settings) if the defaults overlap your network. You also need a Proton VPN account with an eligible dual-stack server and a tailnet where you can register a device and approve exit routes.

### Start the gateway

Download the release Compose file into its own directory. It includes the startup configuration and pins the images. An `.env` file is optional.

```sh
mkdir proton-vpn-gateway && cd proton-vpn-gateway
curl -fLO https://github.com/nbsp1221/proton-vpn-gateway/releases/latest/download/compose.yaml
docker compose up -d
docker compose exec web gateway access
```

In a stack manager, paste the same file into a new project and deploy it. Open the web container's terminal and run `gateway access`. For Git-based installs, clone the repository, check out the desired release tag, and start the root Compose file.

The last command prints the console address and the installation's private access token. Open the console and enter the token. To serve the console on your own domain, see [Connect Caddy](docs/operations.md#connect-caddy). For a remote host using the defaults, run the following command on your computer and open `http://127.0.0.1:9180` there.

```sh
ssh -N -L 9180:127.0.0.1:9180 user@linux-host
```

### Connect your accounts

![First-run console showing the Tailscale sign-in link and the Proton VPN setup button](docs/first-run.png)

Open **Settings**. Follow the Tailscale link to register the gateway in your tailnet. Limit access to the exit node and its TCP 8888 proxy to intended clients. [Tailscale exit-node setup](https://tailscale.com/kb/1103/exit-nodes)

Choose **Connect account** in Proton VPN and enter your credentials and authenticator code if needed. The initial route uses the lowest reported load among eligible servers, then keeps that country until you choose another. Either account can be connected first.

**Setup is complete** when Tailscale shows **Connected to your tailnet**, the active Proton route shows **Connected**, and **Public egress** shows verified IPv4 and IPv6 addresses. Approve the advertised exit routes if required by your tailnet. You can now choose which devices or apps should use the gateway.

### Control internet access

With the VPN on, the gateway only forwards internet traffic after verifying the Proton route. Proton outages block client internet access. Turning the VPN off explicitly uses the server's ordinary internet connection for both the exit and the app proxy. Enable **Block internet when VPN is off** to disconnect both instead. The Tailscale identity and console remain available in all three modes.

## Choose a route

| To route… | On the client |
| --- | --- |
| A device | Select **proton-exit** in Tailscale's exit-node menu. |
| One app | Leave the device's exit node off and set the app's HTTP proxy to `http://proton-exit:8888`. Use the node's Tailscale IP if MagicDNS is disabled. |

Choose **Exit country**, select **Automatic** or **Pinned**, then **Apply route**. Both paths follow the verified route. Switching can interrupt open connections. The gauge shows Proton's reported server load as a percentage. Throughput and latency depend on the client and route.

Compare the console's IPv4 and IPv6 addresses with both client paths to verify the result. [Client verification](docs/verification.md)

## Configuration and updates

Set optional values in a project `.env` file to change the node name, console port or refresh interval. Choose a distinct `TS_HOSTNAME` if your tailnet already has a node called `proton-exit`. The console binds to loopback by default. Use an SSH forward or HTTPS for remote browser access.

The web image is `ghcr.io/nbsp1221/proton-vpn-gateway`. Gluetun and Tailscale use upstream images pinned in [compose.yaml](compose.yaml). See [the operations guide](docs/operations.md) for updates, failover and backups.

## How traffic flows

```mermaid
flowchart LR
    Device["Device using the exit node"] --> TS["Tailscale"]
    App["App using the HTTP proxy"] --> TS
    TS --> Switch["Egress policy · forwarding, HTTP proxy and DNS"]
    Switch -->|Verified VPN route| WG["Gluetun · WireGuard"] --> Proton["Proton VPN"]
    Switch -->|VPN off · direct access selected| ISP["Server internet connection"]
    Switch -->|VPN enabled · route unavailable| Block["Internet blocked"]
    Switch -->|VPN off · blocking selected| Block
    UI["Web console"] -.-> Switch
    UI -.-> WG
```

## Development

See [Contributing](CONTRIBUTING.md) for the source layout, local development setup and build checks.

## License

[GPL-3.0-only](LICENSE). This is an independent project. [Third-party notices](THIRD_PARTY.md)
