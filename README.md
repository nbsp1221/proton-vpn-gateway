# Proton VPN Gateway

Route apps through an HTTP proxy or select a Tailscale exit node for a whole device. Both use the connection chosen in the web console (English / 한국어, Light / Dark). The default is blocked until an operator applies a connection.

## Run on Linux

Use a Linux Docker host with `/dev/net/tun`, Docker Engine 28.0 or newer, and Docker Compose 2.36 or newer. Place the release's `compose.yaml` in a directory on the host (see [`.env.example`](.env.example) for optional overrides), then run:

```sh
docker compose up -d
docker compose exec console gateway access
```

The access command prints the console URL and this installation's private administrator token. Enter the token in the browser to unlock the console. Use **Lock** (or **Lock console** in Settings) to end the browser session independently of Proton.

The console is published on the host at `127.0.0.1:9180`. From another computer you can forward it over SSH:

```sh
ssh -NT \
  -L 127.0.0.1:9180:127.0.0.1:9180 \
  -L 127.0.0.1:8888:127.0.0.1:8888 user@linux-host
```

> **Note for Safari users**: Because the console sets a `Secure` (`__Host-`) session cookie, open `http://localhost:9180/` (or use an HTTPS reverse proxy) rather than `http://127.0.0.1:9180/` in Safari.

To use your own HTTPS reverse proxy, set `CONSOLE_URL` to the public origin and forward requests to the console, preserving the `Host` header. A proxy on the host can use the loopback port. A containerized proxy can use port 8080 on a shared Docker network. The operator manages the domain, certificates and public access.

The console uses Litestar's 14-day server session lifetime. To override it, set `CONSOLE_SESSION_MAX_AGE_SECONDS` to a positive number of seconds in your Compose environment or adjacent `.env` file and recreate the console. The browser still receives a session cookie.

The host publishes the app proxy on `127.0.0.1:8888` by default. Set `PROXY_PORT` to change the host port. The tailnet proxy always listens on port 8888. To share it on a LAN, set `PROXY_BIND` to the host's LAN address. Setting it to `0.0.0.0` publishes it on every IPv4 interface. Anyone who can reach that port can use the enabled proxy without signing in. The operator controls network access through the bind address, routing and firewall. Connections to the gateway's Tailscale address use the tailnet's existing access rules.

## Connect

The Tailscale node name defaults to `vpn-gateway`. To choose another name, set `TS_HOSTNAME` in the `.env` file beside `compose.yaml` and run `docker compose up -d tailscale`.

1. Open [the web console](http://127.0.0.1:9180/), unlock it with the installation token, and sign in to Proton in **Settings**. Complete an authenticator challenge when prompted.
2. In **Overview**, click **Connect VPN** to choose a recommended server. Its country becomes the selected exit country. You can switch **Exit country** (with **Recommended country (Auto)**) or open **Servers** to filter by load tier (1–75% Low · 76–90% Medium · 91–100% High) and pin a specific server. The console verifies IPv4 and IPv6 HTTPS requests through sing-box before opening client traffic.
3. The app proxy is off on a new installation. Toggle **App HTTP proxy** in **Overview** to enable it immediately without restarting the VPN. Connect the app to `http://127.0.0.1:8888` through the SSH forward, or use the displayed tailnet address from a tailnet device.
4. For a whole device, click **Sign in to Tailscale**. The gateway automatically advertises its IPv4 and IPv6 exit routes. On first registration, a tailnet admin opens the gateway in [Machines](https://login.tailscale.com/admin/machines), chooses **Edit route settings**, enables **Use as exit node**, and saves. When the web console shows **Available**, select the gateway on the client device.
5. Clicking **Turn VPN off** uses the host's ordinary internet connection by default. Enable **Block internet while VPN is off** in **Settings** to block both paths on deliberate disconnect, too. A VPN fault always blocks client traffic. Stopping exit advertisements and disabling the app proxy are independent controls.

Proton determines which servers your account can use. Automatic routing excludes Secure Core and Tor. Manual connections require a verified dual-stack server type. Secure Core and Tor have not passed that qualification. The directory also shows account servers that cannot be selected when switched to **All catalog**.

Automatic mode chooses the lowest Proton score in the selected country. When the SDK refreshes server loads, it checks whether the current server is at least 91% loaded. It switches only if another eligible server in the same country has a lower score and is at most 90% loaded. A switch can interrupt existing connections. If the first connectivity check with a newly issued key fails, automatic recovery retries the same eligible server and key once. If that check also fails, the next alternative search skips the failed server and its known entry IP. A pinned server stays selected during recovery. If its tunnel fails, client traffic stays blocked until that server works or you change the selection.

## Operation

The console runs sing-box in its container network namespace. The Tailscale container forwards exit traffic to it over an internal Docker network. The exit node uses Proton DNS through the VPN or the deployment's DNS in direct mode. If a client addresses another DNS server explicitly, the gateway forwards that request over the selected route.

The gateway checks HTTPS connectivity through the selected route before opening traffic and once a minute while healthy. VPN mode requires IPv4 and IPv6. Direct mode requires IPv4. Each family tries Cloudflare first and Google if needed. A failed check blocks clients while the gateway checks again. A second failure stops the engine. When a route opens, the gateway looks up its public IP addresses for display through ipify, using icanhazip as a fallback. A lookup outage leaves the address unknown and the healthy route open.

The gateway renews the active Proton certificate at Proton's scheduled refresh time using the same WireGuard key. A successful renewal keeps existing connections open. If Proton is temporarily unreachable, a healthy tunnel can keep carrying traffic until the certificate expires. At expiry the gateway stops that tunnel and requires a verified VPN connection before reopening traffic.

Compose stores the Proton session, route settings and certificate in the `account` volume, and the Tailscale node identity in `ts-state`. Keep the same Compose project name and volumes when updating. Replacing the container then reuses the approved node. Deleting `ts-state` creates a new identity on the next registration and requires a new approval.

Pick non-overlapping `TRANSIT_PREFIX` and `TRANSIT_PREFIX6` values if the default internal subnets conflict with your network. For example the IPv4 value `172.30.248` selects `172.30.248.0/28`.

To uninstall, sign out of Proton in the console to revoke issued route certificates, remove the node in Tailscale Machines, and stop the SSH forward. From the original checkout, using the original Compose project name:

```sh
docker compose down --volumes --rmi local
```

## Development

From a source checkout, build both images with `docker compose -f compose.yaml -f compose.build.yaml build`. The Tailscale image adds the gateway's startup script to the official Tailscale image.

The Linux image uses `uv` and `uv.lock` for Litestar and Uvicorn. The virtual environment also imports Debian Python packages because Proton distributes the Linux SDK through apt. The frontend uses Node 24 and the `pnpm` version in `web/package.json`.

```sh
# Backend checks
uv sync --locked
uv run ruff format --check
uv run ruff check
uv run ty check
uv run pytest

# Frontend checks
cd web
pnpm install --frozen-lockfile
pnpm format:check
pnpm lint
pnpm typecheck
pnpm test
pnpm build
```

The backend uses [Proton's server selection](https://github.com/ProtonVPN/python-proton-vpn-api-core/blob/v6.2.0/proton/vpn/session/servers/logicals.py), [sing-box WireGuard endpoints](https://sing-box.sagernet.org/configuration/endpoint/wireguard/) and [TUN](https://sing-box.sagernet.org/configuration/inbound/tun/). Tailscale registration and approval follow the [Docker integration](https://tailscale.com/docs/features/containers/docker) and [exit-node setup](https://tailscale.com/docs/features/exit-nodes).

## Releases

For a user-visible change, run `pnpm install --frozen-lockfile` and `pnpm changeset` from the repository root. Include the generated Changeset in the pull request. Merging changes into `main` updates the Changesets release PR with the changelog, package versions and Compose image tags.

Merge the release PR to run the hygiene, Python and web checks, build both images on native Linux amd64 and arm64 runners, and test a fresh Compose installation on each. The release job publishes the two version tags, verifies anonymous installation, and attaches the tested `compose.yaml` to the GitHub Release. The stable `latest` tags follow the release. On first publication, the package owner must make both GHCR packages public to allow anonymous pulls. If the release paused at that check, rerun the failed job.

## License

Proton VPN Gateway is licensed under [GNU General Public License v3.0 (GPL-3.0-only)](LICENSE). Third-party notices and upstream licenses are documented in [THIRD_PARTY.md](THIRD_PARTY.md).
