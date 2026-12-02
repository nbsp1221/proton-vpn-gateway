FROM node:24-alpine AS frontend
WORKDIR /ui
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run lint && npm run format:check && npm run build

FROM golang:1.26-alpine AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY main.go ./
COPY internal/gateway/ ./internal/gateway/
COPY web/assets.go ./web/
COPY --from=frontend /ui/dist web/dist
RUN go test ./... && go vet ./... && CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/gateway .

FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl gnupg tinyproxy dnsmasq-base iproute2 nftables conntrack && \
    curl -fsSL https://repo.protonvpn.com/debian/dists/stable/main/binary-all/protonvpn-stable-release_1.0.10_all.deb -o /tmp/release.deb && \
    echo 'c8a9fffb4ebdd63db08ce7f11c9b0ac394064ae6a210feb9ab63a0f7d8d060a7  /tmp/release.deb' | sha256sum -c - && \
    dpkg -i /tmp/release.deb && apt-get update && apt-get install -y --no-install-recommends python3-proton-vpn-api-core=6.2.0 && \
    rm /tmp/release.deb && rm -rf /var/lib/apt/lists/*
RUN install -d -m 0700 -o 1000 -g 1000 /state /profiles /session
ENV HOME=/session PYTHONDONTWRITEBYTECODE=1
COPY --from=build /out/gateway /usr/local/bin/gateway
COPY deploy/egress/ /opt/gateway/egress/
COPY internal/proton/client.py /app/proton_client.py
RUN chmod 0644 /app/proton_client.py
USER 1000:1000
ENTRYPOINT ["gateway"]

COPY LICENSE THIRD_PARTY.md /usr/share/doc/proton-vpn-gateway/
COPY licenses/ /usr/share/doc/proton-vpn-gateway/licenses/
