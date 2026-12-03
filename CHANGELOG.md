# proton-vpn-gateway

## 0.1.0

### Minor Changes

- 2f4fdf6: Connect Tailscale from the console and switch the shared exit and app proxy between Proton, the host internet connection, and blocked mode.
  
  The console asks you to review a changed blocking preference before turning off the VPN and shows how to recover an invalid saved policy once the egress switch is available.
- 85718d5: Route a Tailscale exit node and an application HTTP proxy through the same Proton VPN tunnel. Use the web console to choose a country, compare server loads, and switch between automatic selection and a pinned server.
- 2f4fdf6: Connect directly to the Tailscale exit node while keeping forwarded internet traffic and the app proxy behind Proton VPN. Deployments require Docker Engine 28+, Compose 2.36+, a free UDP port and unused IPv4 and IPv6 transit subnets.
