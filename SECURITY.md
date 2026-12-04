# Security Policy

## Supported Versions

Only the current `0.2.x` release line receives security fixes. `v0.1.0` was an early prototype and is unsupported.

| Version | Supported |
| :--- | :--- |
| `0.2.x` | Yes |
| `0.1.x` | No |

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report vulnerabilities privately through [GitHub Private Vulnerability Reporting](https://github.com/nbsp1221/proton-vpn-gateway/security/advisories/new).

Include as much of the following as you can:

- Affected version or image digest
- Deployment topology (Compose overrides, reverse proxy, Docker Engine / Linux kernel version)
- Minimal reproduction steps and observed impact
- Any suggested mitigation

You can expect an initial acknowledgment within 7 days. Once validated, a fix and coordinated advisory will be published in a new release.

## Security Model

Proton VPN Gateway is designed for a single operator running a self-hosted Linux Docker host:

- **Fail-closed egress**: Client traffic is blocked on startup and on any VPN verification fault through `nftables` forwarding rules (`policy drop`).
- **Loopback-first admin surface**: The web console binds to `127.0.0.1:9180` by default, requires a `0600` per-installation administrator token, and enforces CSRF tokens, `__Host-` session cookies, and an allowed `Host` list.
- **Private-network isolation**: Both the HTTP proxy and exit TUN reject private destinations (`ip_is_private`) in `sing-box` routing, except explicit Proton tunnel DNS (`10.2.0.1:53`) in VPN mode.
- **Unauthenticated HTTP proxy warning**: Binding `PROXY_BIND` to a LAN address or `0.0.0.0` exposes the enabled HTTP proxy without authentication to any host that can reach that port. Prefer `127.0.0.1` + SSH forwarding or tailnet access controls.
