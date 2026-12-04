FROM tailscale/tailscale:v1.104.7

LABEL org.opencontainers.image.title="Proton VPN Gateway Tailscale" \
      org.opencontainers.image.description="Tailscale exit-node and tailnet proxy sidecar for Proton VPN Gateway" \
      org.opencontainers.image.url="https://github.com/nbsp1221/proton-vpn-gateway" \
      org.opencontainers.image.documentation="https://github.com/nbsp1221/proton-vpn-gateway#readme" \
      org.opencontainers.image.licenses="GPL-3.0-only"

COPY start.sh /gateway-start.sh
ENTRYPOINT ["/bin/sh", "/gateway-start.sh"]
