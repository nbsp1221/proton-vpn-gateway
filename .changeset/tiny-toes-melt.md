---
proton-vpn-gateway: patch

---

Keep the VPN available when only IPv6 connectivity fails. IPv4 is used to verify the route, and IPv6 traffic in VPN mode still stays on the tunnel.

Give a newly opened VPN tunnel a short window to pass verification before reporting a connection failure.
