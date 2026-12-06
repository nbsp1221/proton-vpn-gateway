---
"proton-vpn-gateway": minor
---

Run the web console independently from the VPN gateway. The app proxy and Tailscale exit node continue working while the console is stopped. Use `docker compose exec gateway gateway status` to inspect the route or `docker compose exec gateway gateway connect COUNTRY [SERVER]` to select a Proton route from the host.

To upgrade, replace your Compose file with the release version, pull the images, and run `docker compose up -d`. The console issues a new administrator token. Run `docker compose exec console gateway access` and use the new token to unlock it. Keep your Compose project name and existing volumes to reuse the saved Proton session and Tailscale node identity.
