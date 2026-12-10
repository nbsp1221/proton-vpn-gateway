ARG UV_VERSION=0.12.17
ARG PNPM_VERSION=12.18.0
ARG TAILSCALE_VERSION=v1.104.7
ARG SING_BOX_VERSION=1.14.7
ARG PROTON_API_CORE_VERSION=6.2.0

FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

FROM --platform=$BUILDPLATFORM ghcr.io/pnpm/pnpm:${PNPM_VERSION}-alpine AS pnpm

FROM tailscale/tailscale:${TAILSCALE_VERSION} AS tailscale

FROM debian:trixie-slim AS base
ARG PROTON_API_CORE_VERSION

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && curl -fsSLo /tmp/proton.deb \
        https://repo.protonvpn.com/debian/dists/stable/main/binary-all/protonvpn-stable-release_1.0.10_all.deb \
    && echo 'c8a9fffb4ebdd63db08ce7f11c9b0ac394064ae6a210feb9ab63a0f7d8d060a7  /tmp/proton.deb' | sha256sum -c - \
    && apt-get install -y --no-install-recommends /tmp/proton.deb \
    && apt-get update \
    && apt-get install -y --no-install-recommends "python3-proton-vpn-api-core=${PROTON_API_CORE_VERSION}" \
    && rm -rf /var/lib/apt/lists/* /tmp/proton.deb

WORKDIR /app

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1

COPY pyproject.toml uv.lock ./

# Proton ships its Linux SDK through apt for the distribution's Python.
RUN --mount=from=uv,source=/uv,target=/bin/uv \
    uv venv --python /usr/bin/python3 --system-site-packages /opt/venv \
    && uv sync --locked --no-dev --no-install-project

RUN useradd --create-home --uid 1000 gateway \
    && install -d -m 0700 -o gateway -g gateway \
        /home/gateway/.config /home/gateway/.config/gateway /run/gateway

FROM --platform=$BUILDPLATFORM node:24-alpine AS ui

COPY --from=pnpm /opt/pnpm /opt/pnpm
ENV PATH="/opt/pnpm:$PATH"

WORKDIR /web

COPY web/package.json web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY web/ ./
RUN pnpm build

FROM base AS runtime
ARG TARGETARCH
ARG SING_BOX_VERSION

RUN apt-get update \
    && apt-get install -y --no-install-recommends iproute2 nftables util-linux \
    && rm -rf /var/lib/apt/lists/*

RUN case "${TARGETARCH}" in \
        amd64) sha="f75e976ec0159c7d4734708d66247303a3f5c923614aa37c5764bfd82e57b97a" ;; \
        arm64) sha="281d1ac13395622b14c79db146403fdae6d16b1eb7ac421dfbc29e55a6e0d54a" ;; \
        *) echo "Unsupported TARGETARCH: ${TARGETARCH}" >&2; exit 1 ;; \
    esac \
    && archive="sing-box-${SING_BOX_VERSION}-linux-${TARGETARCH}" \
    && curl -fsSL "https://github.com/SagerNet/sing-box/releases/download/v${SING_BOX_VERSION}/${archive}.tar.gz" \
        -o /tmp/engine.tgz \
    && echo "${sha}  /tmp/engine.tgz" | sha256sum -c - \
    && tar xzf /tmp/engine.tgz -C /usr/local/bin --strip-components=1 "${archive}/sing-box" \
    && rm -f /tmp/engine.tgz

COPY --from=tailscale /usr/local/bin/tailscale /usr/local/bin/tailscale

COPY src/ ./src/
RUN --mount=from=uv,source=/uv,target=/bin/uv \
    uv sync --locked --no-dev --no-editable

COPY --chmod=755 docker/gateway-start.sh /usr/local/bin/gateway-start
COPY --chmod=755 docker/gateway-access /usr/local/bin/gateway
COPY --from=ui /web/dist ./public
COPY LICENSE THIRD_PARTY.md /usr/share/doc/proton-vpn-gateway/
COPY licenses/ /usr/share/doc/proton-vpn-gateway/licenses/

ENV HOME=/home/gateway \
    PYTHONDONTWRITEBYTECODE=1

LABEL org.opencontainers.image.title="Proton VPN Gateway" \
      org.opencontainers.image.description="Self-hosted Proton VPN gateway and web console for a Tailscale exit node and HTTP proxy" \
      org.opencontainers.image.url="https://github.com/nbsp1221/proton-vpn-gateway" \
      org.opencontainers.image.documentation="https://github.com/nbsp1221/proton-vpn-gateway#readme" \
      org.opencontainers.image.licenses="GPL-3.0-only"

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS --max-time 3 --unix-socket /run/gateway/control.sock http://gateway/health >/dev/null || exit 1

CMD ["/bin/sh", "/usr/local/bin/gateway-start"]
