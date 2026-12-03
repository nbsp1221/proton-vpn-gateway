---
"proton-vpn-gateway": minor
---

Install from one version-pinned Compose file and connect the console to an existing reverse proxy. The console and startup logs explain first-time setup, and Tailscale allows more time for interactive enrollment.

The dashboard distinguishes the current route from the last verified exit addresses and shows when internet access is blocked. If the first status check fails, you can retry it from the console.

Each release tests a fresh installation with its version-pinned Compose file. The publish job verifies that the downloadable file matches the tested copy before updating the GHCR `latest` tag.
