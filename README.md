<div align="center">

<img src="docs/images/logo.svg" width="84" height="84" alt="Proton VPN Gateway logo" />

<h1>Proton VPN Gateway</h1>

<p><strong>Self-hosted Proton VPN gateway for a Tailscale exit node and an HTTP proxy, managed from a clean web console.</strong></p>

<p>
  <strong>English</strong> · <a href="README.ko.md">한국어</a>
</p>

<p>
  <a href="https://github.com/nbsp1221/proton-vpn-gateway/releases/latest"><img src="https://img.shields.io/github/v/release/nbsp1221/proton-vpn-gateway?style=flat-square&color=10b981" alt="Latest release" /></a>
  <a href="https://github.com/nbsp1221/proton-vpn-gateway/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/nbsp1221/proton-vpn-gateway/ci.yml?branch=main&style=flat-square&label=CI" alt="CI status" /></a>
  <a href="https://github.com/nbsp1221/proton-vpn-gateway/pkgs/container/proton-vpn-gateway"><img src="https://img.shields.io/badge/ghcr.io-amd64%20%7C%20arm64-27272a?style=flat-square&logo=docker&logoColor=white" alt="Multi-arch GHCR images" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/nbsp1221/proton-vpn-gateway?style=flat-square&color=3f3f46" alt="License GPL-3.0" /></a>
</p>

<p>
  <a href="#features">Features</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="#operation">Operation</a> ·
  <a href="#development">Development</a>
</p>

</div>

<br />

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/overview-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="docs/images/overview-light.png" />
    <img src="docs/images/overview-dark.png" alt="Proton VPN Gateway Overview console" width="920" />
  </picture>
</p>

## Features

- **Shared Tunnel, Dual Entry Points** — Route whole devices via a **Tailscale exit node** and individual apps via an **HTTP proxy** (`:8888`) through the same Proton VPN tunnel, toggled independently without restarting the VPN.
- **Fail-Closed by Default** — Starts with all client traffic blocked. If IPv4 connectivity verification fails, `nftables` blocks forwarding until the route is verified again. You can also keep traffic blocked when intentionally turning off the VPN.
- **Dual-Stack WireGuard on `sing-box`** — Supports IPv4 and IPv6 through the VPN tunnel, blocks private-network destinations (`ip_is_private`), and uses Proton tunnel DNS (`10.2.0.1:53`).
- **Official Proton Linux SDK** — Sign in with your Proton account and 2FA right from the web console. Issues per-route persistent WireGuard certificates, renews them automatically without dropping active connections, and revokes keys cleanly on switch or sign-out.
- **Smart Server Directory & Load Rebalancing** — Filter eligible dual-stack servers by country, search query, and Proton 3-tier load (`1–75% Low`, `76–90% Medium`, `91–100% High`). Pin a specific server or stay on automatic Proton recommendation with overload rebalancing.
- **Modern Bilingual Web Console** — Loopback-bound by default, protected by a per-installation admin token, CSRF tokens, and `__Host-` session cookies. Ships in **English** and **한국어** with **Light** and **Dark** themes.
- **Multi-Arch Linux Containers** — Pre-built `linux/amd64` and `linux/arm64` images published to GHCR with one standalone `compose.yaml`.

<details>
<summary><strong>Preview: Server Directory (3-tier load filtering &amp; pinning)</strong></summary>

<br />

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/servers-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="docs/images/servers-light.png" />
    <img src="docs/images/servers-dark.png" alt="Proton VPN Gateway Server Directory" width="920" />
  </picture>
</p>

</details>

## Architecture

Proton VPN Gateway splits Tailscale ingress from VPN egress across two minimal containers connected by an isolated `transit` bridge (`enable_ip_masquerade: false`), so host/LAN Tailscale traffic stays direct while forwarded exit traffic is strictly gated by `nftables` and `sing-box`:

```mermaid
flowchart LR
    subgraph Clients["Client Devices & Apps"]
        TSClient["Tailscale Device<br/>(Exit Node Client)"]
        AppClient["Local / Tailnet App<br/>(HTTP Proxy Client)"]
    end

    subgraph Stack["Docker Compose Stack (Linux Host)"]
        subgraph TS["tailscale container"]
            Tailscaled["tailscaled + serve :8888<br/>(policy routing table 123)"]
        end

        subgraph Gateway["gateway container"]
            NFT["nftables fail-closed<br/>(transit ↔ sbtun)"]
            SingBox["sing-box<br/>(HTTP :8888 + TUN sbtun + DNS)"]
            Control["Local control socket<br/>(policy, certificates, recovery)"]
        end

        subgraph Console["console container"]
            Litestar["Admin Web UI<br/>(127.0.0.1:9180)"]
        end
    end

    Proton["Proton VPN<br/>Dual-Stack WireGuard"]
    WAN["Direct Host WAN<br/>(only when VPN off &amp; allowed)"]

    TSClient -->|"Tailscale WireGuard"| Tailscaled
    AppClient -->|"127.0.0.1:8888 / tailnet:8888"| SingBox
    Tailscaled -->|"transit bridge (no host NAT)"| NFT
    NFT --> SingBox
    Litestar -. "Unix socket" .-> Control
    Control -. "applies policy" .-> SingBox
    SingBox -->|"VPN mode (IPv4 + IPv6)"| Proton
    SingBox -. "Direct mode (optional)" .-> WAN
```

## Quick Start

### Requirements

- Linux Docker host with `/dev/net/tun`
- **Docker Engine 28.0** or newer
- **Docker Compose 2.36** or newer

### 1. Download `compose.yaml` and start the stack

```sh
mkdir -p proton-vpn-gateway && cd proton-vpn-gateway
curl -fsSLO https://github.com/nbsp1221/proton-vpn-gateway/releases/latest/download/compose.yaml
docker compose up -d
docker compose exec console gateway access
```

`gateway access` prints the console URL and this installation's private administrator token.

### 2. Open the console

The console binds to `127.0.0.1:9180` on the Docker host. From another machine, forward both ports over SSH:

```sh
ssh -NT \
  -L 127.0.0.1:9180:127.0.0.1:9180 \
  -L 127.0.0.1:8888:127.0.0.1:8888 user@linux-host
```

> [!NOTE]
> **Safari users**: Because the console sets a `Secure` (`__Host-`) session cookie, open `http://localhost:9180/` (or use an HTTPS reverse proxy) rather than `http://127.0.0.1:9180/` in Safari.

<details>
<summary><strong>Optional: Serve the console behind an HTTPS reverse proxy (Caddy example)</strong></summary>

Set `CONSOLE_URL` to your public HTTPS origin in `.env` (for example `CONSOLE_URL=https://vpn.example.com`), declare your existing proxy network in a `compose.override.yaml` beside `compose.yaml`, and recreate the console container (`docker compose up -d console`):

```yaml
# compose.override.yaml
services:
  console:
    networks:
      proxy:
        aliases:
          - proton-vpn-gateway

networks:
  proxy:
    external: true
```

Forward requests from Caddy to `proton-vpn-gateway:8080` while preserving the `Host` header:

```caddyfile
vpn.example.com {
    reverse_proxy proton-vpn-gateway:8080
}
```

> Once `CONSOLE_URL` is set, open that HTTPS URL in the browser.

</details>

### 3. Connect Proton VPN & Tailscale

1. Open [http://127.0.0.1:9180/](http://127.0.0.1:9180/), unlock the console with the administrator token, and sign in to Proton under **Settings** (completing 2FA if enabled).
2. In **Overview**, click **Connect VPN** to connect to a recommended dual-stack server, switch **Exit country**, or open **Servers** to filter by load tier and pin a specific server.
3. Toggle **App HTTP proxy** in **Overview** to enable `http://127.0.0.1:8888` (and the tailnet proxy URL) without restarting the tunnel.
4. Click **Sign in to Tailscale** to register the gateway node, then approve **Use as exit node** in [Tailscale Machines](https://login.tailscale.com/admin/machines). Once **Overview** displays **Available**, select the gateway as an exit node on your devices.
5. Click **Turn VPN off** to return to the host connection, or enable **Block internet while VPN is off** in **Settings** for strict kill-switch behavior even on deliberate disconnect.

## Configuration

Copy [`.env.example`](.env.example) to `.env` beside `compose.yaml` to customize any setting:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `GATEWAY_VERSION` | `0.2.0` | Container image tag to run (`0.2.0`, `latest`, etc.) |
| `CONSOLE_PORT` | `9180` | Host loopback port for the web console (`127.0.0.1:<port>`) |
| `CONSOLE_URL` | `http://127.0.0.1:${CONSOLE_PORT}` | Public origin used for allowed-host and CSRF checks |
| `CONSOLE_SESSION_MAX_AGE_SECONDS` | *(14 days)* | Optional server-side session lifetime override in seconds (the browser still receives a session cookie) |
| `PROXY_BIND` | `127.0.0.1` | Host IPv4 bind address for the app HTTP proxy (`0.0.0.0` exposes on all interfaces without auth) |
| `PROXY_PORT` | `8888` | Host port for the app HTTP proxy (tailnet proxy always listens on `8888`) |
| `TS_HOSTNAME` | `vpn-gateway` | Tailscale node hostname shown in your tailnet |
| `TRANSIT_PREFIX` | `172.30.248` | Internal IPv4 `/28` prefix for `gateway ↔ tailscale` transit |
| `TRANSIT_PREFIX6` | `fd48:7076:6700:1` | Internal IPv6 `/64` prefix for `gateway ↔ tailscale` transit |

## Operation

### Operate without the web console

After signing in to Proton, you can stop the console and continue using the exit node and app proxy. Use the local CLI from the gateway container to inspect or change the route.

```sh
docker compose exec gateway gateway status
docker compose exec gateway gateway connect JP
docker compose exec gateway gateway connect JP 'JP#160'
```

Omit the server name to use automatic selection within the country. Quote the name when pinning a server. The gateway restores the saved route after a restart, and both client paths stay blocked until the route is verified.

### Routing & DNS

- Exit-node traffic uses Proton DNS (`10.2.0.1`) in VPN mode or the deployment's local resolver in direct mode. Clients explicitly addressing another DNS server (including `10.2.0.1:53` over UDP/TCP in VPN mode) are forwarded through the active route.
- Both the app proxy and exit TUN reject RFC 1918 / private destinations (`ip_is_private`) so clients cannot pivot into host loopback or LAN services behind the gateway.
- Automatic selection excludes Secure Core and Tor; manual connections require a verified dual-stack (`IPv6`) server. Full account servers remain browsable under **All catalog**.

### Verification, Recovery & Certificate Renewal

- Before opening client traffic and every 60 seconds while healthy, the gateway verifies IPv4 HTTPS through `sing-box` (Cloudflare first, Google as a fallback). At VPN startup, if both checks fail, the gateway keeps traffic blocked and rechecks the same tunnel for up to 8 seconds. On an active route, the first failed check blocks client traffic and a second failure stops the engine and starts recovery. In VPN mode, IPv6 stays on the tunnel and an IPv6-only outage leaves working IPv4 traffic available.
- When Proton refreshes server loads and the active automatic server reaches `≥ 91%` load, the gateway switches only if another eligible server in the same country has a lower score and `≤ 90%` load.
- Active Proton WireGuard certificates are renewed at Proton's scheduled refresh time using the same key so live connections stay open. Expired certificates stop the tunnel until a verified connection is re-established.

### Persistence & Uninstall

- Compose stores the Proton session, route policy, and active certificate in `account`, the admin token in `console-state`, and the Tailscale node identity in `ts-state`. Keep the same Compose project name and volumes to preserve them.
- To uninstall cleanly, sign out of Proton in **Settings** (revoking issued route certificates), remove the node in [Tailscale Machines](https://login.tailscale.com/admin/machines), and run:

```sh
docker compose down --volumes --rmi local
```

## Development

Build both images locally from a source checkout:

```sh
docker compose -f compose.yaml -f compose.build.yaml build
```

Run the backend and frontend checks:

```sh
# Backend (Python + uv)
uv sync --locked
uv run ruff format --check
uv run ruff check
uv run ty check
uv run pytest

# Frontend (Node 24 + pnpm)
cd web
pnpm install --frozen-lockfile
pnpm format:check
pnpm lint
pnpm typecheck
pnpm test
pnpm build
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for development conventions, Changesets release workflow, and PR guidelines. For vulnerability reporting and the security model, see [SECURITY.md](SECURITY.md).

## Built With

- [python-proton-vpn-api-core](https://github.com/ProtonVPN/python-proton-vpn-api-core) — Official Proton VPN Linux SDK & server scoring
- [sing-box](https://sing-box.sagernet.org/) — WireGuard endpoint, TUN stack, DNS, and HTTP proxy engine
- [Tailscale](https://tailscale.com/docs/features/exit-nodes) — Exit-node routing and tailnet proxy serving
- [Litestar](https://litestar.dev/) & [React](https://react.dev/) + [shadcn/ui](https://ui.shadcn.com/) — Backend API and web console

## License

Proton VPN Gateway is licensed under the [GNU General Public License v3.0 (GPL-3.0-only)](LICENSE). Third-party notices and upstream licenses are documented in [THIRD_PARTY.md](THIRD_PARTY.md).
