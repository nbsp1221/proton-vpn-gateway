<div align="center">

<img src="docs/images/logo.svg" width="84" height="84" alt="Proton VPN Gateway logo" />

<h1>Proton VPN Gateway</h1>

<p><strong>Tailscale Exit Node와 HTTP 프록시를 하나의 Proton VPN 터널로 라우팅하는 셀프호스팅 게이트웨이 및 웹 콘솔</strong></p>

<p>
  <a href="README.md">English</a> · <strong>한국어</strong>
</p>

<p>
  <a href="https://github.com/nbsp1221/proton-vpn-gateway/releases/latest"><img src="https://img.shields.io/github/v/release/nbsp1221/proton-vpn-gateway?style=flat-square&color=10b981" alt="Latest release" /></a>
  <a href="https://github.com/nbsp1221/proton-vpn-gateway/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/nbsp1221/proton-vpn-gateway/ci.yml?branch=main&style=flat-square&label=CI" alt="CI status" /></a>
  <a href="https://github.com/nbsp1221/proton-vpn-gateway/pkgs/container/proton-vpn-gateway"><img src="https://img.shields.io/badge/ghcr.io-amd64%20%7C%20arm64-27272a?style=flat-square&logo=docker&logoColor=white" alt="Multi-arch GHCR images" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/nbsp1221/proton-vpn-gateway?style=flat-square&color=3f3f46" alt="License GPL-3.0" /></a>
</p>

<p>
  <a href="#주요-기능">주요 기능</a> ·
  <a href="#아키텍처">아키텍처</a> ·
  <a href="#빠른-시작">빠른 시작</a> ·
  <a href="#환경변수-설정">환경변수 설정</a> ·
  <a href="#동작-방식">동작 방식</a> ·
  <a href="#개발">개발</a>
</p>

</div>

<br />

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/overview-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="docs/images/overview-light.png" />
    <img src="docs/images/overview-dark.png" alt="Proton VPN Gateway 웹 콘솔 개요 화면" width="920" />
  </picture>
</p>

## 주요 기능

- **단일 터널 · 이중 진입점** — 기기 전체 트래픽용 **Tailscale Exit Node**와 개별 앱용 **HTTP 프록시**(`:8888`)가 하나의 Proton VPN 터널을 공유하며, VPN 재시작 없이 각 진입점을 독립적으로 켜고 끌 수 있습니다.
- **기본 차단(Fail-Closed)** — 최초 설치 시 모든 클라이언트 트래픽을 차단합니다. IPv4 연결 검증에 실패하면 `nftables`가 경로를 다시 검증할 때까지 포워딩을 차단합니다. VPN을 직접 끌 때도 인터넷을 차단할 수 있습니다.
- **듀얼스택 WireGuard (`sing-box`)** — VPN 터널에서 IPv4와 IPv6를 지원하고 사설망 목적지(`ip_is_private`)를 차단하며 Proton 터널 DNS(`10.2.0.1:53`)를 사용합니다.
- **공식 Proton Linux SDK 통합** — 웹 콘솔에서 Proton 로그인과 2FA 인증을 직접 완료합니다. 영구 WireGuard 인증서를 자동 발급하고, 활성 연결을 끊지 않은 채 갱신하며, 서버 전환·로그아웃 시 기존 키를 안전하게 폐기합니다.
- **3단계 부하 서버 디렉터리 & 자동 리밸런싱** — 국가, 검색어, Proton 3단계 부하(`1–75% 여유`, `76–90% 보통`, `91–100% 혼잡`)로 듀얼스택 서버를 탐색하고 고정하거나, 과부하 시 자동 전환되는 Proton 추천 모드를 사용할 수 있습니다.
- **다국어 · 다크/라이트 웹 콘솔** — 기본 루프백 바인딩, 설치별 관리자 토큰, CSRF 보호, `__Host-` 세션 쿠키를 적용했으며 **한국어 / English**와 **다크 / 라이트 테마**를 기본 지원합니다.
- **멀티아키텍처 Docker 배포** — `linux/amd64`와 `linux/arm64` 이미지를 GHCR에 공식 배포하며 단일 `compose.yaml`로 바로 실행할 수 있습니다.

<details>
<summary><strong>화면 미리보기: 서버 디렉터리 (3단계 부하 필터링 및 서버 고정)</strong></summary>

<br />

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/servers-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="docs/images/servers-light.png" />
    <img src="docs/images/servers-dark.png" alt="Proton VPN Gateway 서버 디렉터리 화면" width="920" />
  </picture>
</p>

</details>

## 아키텍처

Tailscale 인바운드와 VPN 이그레스를 격리된 `transit` 브리지(`enable_ip_masquerade: false`)로 연결된 두 컨테이너로 분리해, 같은 LAN/Tailnet 직접 통신은 방해하지 않으면서 포워딩되는 출구 트래픽만 `nftables`와 `sing-box`로 엄격하게 제어합니다.

```mermaid
flowchart LR
    subgraph Clients["클라이언트 기기 및 앱"]
        TSClient["Tailscale 기기<br/>(Exit Node 사용)"]
        AppClient["로컬 / Tailnet 앱<br/>(HTTP 프록시 사용)"]
    end

    subgraph Stack["Docker Compose 스택 (Linux 호스트)"]
        subgraph TS["tailscale 컨테이너"]
            Tailscaled["tailscaled + serve :8888<br/>(정책 라우팅 table 123)"]
        end

        subgraph Console["console 컨테이너"]
            NFT["nftables 기본 차단<br/>(transit ↔ sbtun)"]
            SingBox["sing-box<br/>(HTTP :8888 + TUN sbtun + DNS)"]
            Litestar["Litestar 콘솔 + 웹 UI<br/>(127.0.0.1:9180)"]
        end
    end

    Proton["Proton VPN<br/>듀얼스택 WireGuard"]
    WAN["호스트 일반 회선<br/>(VPN 꺼짐 + 직결 허용 시)"]

    TSClient -->|"Tailscale WireGuard"| Tailscaled
    AppClient -->|"127.0.0.1:8888 / tailnet:8888"| SingBox
    Tailscaled -->|"transit 브리지 (호스트 NAT 비활성)"| NFT
    NFT --> SingBox
    Litestar -. "정책 및 인증서 관리" .-> SingBox
    SingBox -->|"VPN 모드 (IPv4 + IPv6)"| Proton
    SingBox -. "직결 모드 (선택)" .-> WAN
```

## 빠른 시작

### 요구 사항

- `/dev/net/tun`을 지원하는 Linux Docker 호스트
- **Docker Engine 28.0** 이상
- **Docker Compose 2.36** 이상

### 1. `compose.yaml` 다운로드 및 실행

```sh
mkdir -p proton-vpn-gateway && cd proton-vpn-gateway
curl -fsSLO https://github.com/nbsp1221/proton-vpn-gateway/releases/latest/download/compose.yaml
docker compose up -d
docker compose exec console gateway access
```

`gateway access` 명령이 콘솔 URL과 해당 설치의 관리자 토큰을 출력합니다.

### 2. 웹 콘솔 접속

콘솔은 기본적으로 호스트의 `127.0.0.1:9180`에만 바인딩됩니다. 다른 PC에서는 SSH 포트포워딩으로 접속합니다.

```sh
ssh -NT \
  -L 127.0.0.1:9180:127.0.0.1:9180 \
  -L 127.0.0.1:8888:127.0.0.1:8888 user@linux-host
```

> [!NOTE]
> **Safari 사용자 안내**: 콘솔이 `Secure` (`__Host-`) 세션 쿠키를 사용하므로 Safari에서는 `http://127.0.0.1:9180/` 대신 `http://localhost:9180/` 또는 HTTPS 리버스 프록시 주소로 접속하세요.

<details>
<summary><strong>선택: HTTPS 리버스 프록시 뒤에 배포하기 (Caddy 예시)</strong></summary>

`.env`에 공개 HTTPS 출처(`CONSOLE_URL=https://vpn.example.com`)를 지정하고, `compose.yaml` 옆에 `compose.override.yaml`을 추가해 기존 프록시 네트워크를 선언한 뒤 `docker compose up -d console`로 컨테이너를 재생성하세요.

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

Caddy에서는 `Host` 헤더를 유지한 채 `proton-vpn-gateway:8080`으로 전달합니다.

```caddyfile
vpn.example.com {
    reverse_proxy proton-vpn-gateway:8080
}
```

> `CONSOLE_URL`을 HTTPS 출처로 설정한 뒤에는 `http://127.0.0.1:9180/` 대신 설정한 HTTPS 주소로 접속하세요. `console`의 `default` 네트워크에 설정된 `gw_priority: 1`은 유지해야 외부 출구 트래픽이 프록시 네트워크로 우회하지 않습니다.

</details>

### 3. Proton VPN 및 Tailscale 연결

1. [http://127.0.0.1:9180/](http://127.0.0.1:9180/)을 열어 관리자 토큰으로 잠금을 해제하고 **설정**에서 Proton 계정으로 로그인합니다(2FA 사용 시 코드 입력).
2. **개요**에서 **VPN 연결**을 눌러 추천 듀얼스택 서버에 연결하거나, **출구 국가**를 변경하고 **서버 목록**에서 특정 서버를 고정할 수 있습니다.
3. **개요**의 **앱 HTTP 프록시** 토글을 켜면 VPN 재시작 없이 `http://127.0.0.1:8888` 및 Tailnet 프록시 주소가 활성화됩니다.
4. **Tailscale 로그인**으로 노드를 등록한 뒤 [Tailscale Machines](https://login.tailscale.com/admin/machines)에서 **Use as exit node**를 승인합니다. 콘솔에 **사용 가능**이 표시되면 클라이언트 기기에서 Exit Node로 선택할 수 있습니다.
5. **VPN 끄기**는 기본적으로 호스트 일반 회선으로 전환하며, **설정 → VPN 꺼짐 시 인터넷 차단**을 켜면 수동 해제 시에도 트래픽을 차단합니다.

## 환경변수 설정

`compose.yaml` 옆에 [`.env.example`](.env.example)을 `.env`로 복사해 필요한 값을 조정할 수 있습니다.

| 변수명 | 기본값 | 설명 |
| :--- | :--- | :--- |
| `GATEWAY_VERSION` | `0.2.0` | 실행할 컨테이너 이미지 태그 (`0.2.0`, `latest` 등) |
| `CONSOLE_PORT` | `9180` | 호스트 루프백 콘솔 포트 (`127.0.0.1:<port>`) |
| `CONSOLE_URL` | `http://127.0.0.1:${CONSOLE_PORT}` | 허용 Host 및 CSRF 검증에 사용되는 공개 Origin |
| `CONSOLE_SESSION_MAX_AGE_SECONDS` | *(14일)* | 서버 측 세션 만료 시간(초 단위, 선택 · 브라우저는 세션 쿠키를 유지) |
| `PROXY_BIND` | `127.0.0.1` | 앱 HTTP 프록시 바인드 주소 (`0.0.0.0` 설정 시 인증 없이 모든 인터페이스 노출) |
| `PROXY_PORT` | `8888` | 호스트 앱 HTTP 프록시 포트 (Tailnet 프록시는 항상 `8888`) |
| `TS_HOSTNAME` | `vpn-gateway` | Tailnet에 표시되는 Tailscale 노드 호스트명 |
| `TRANSIT_PREFIX` | `172.30.248` | `console ↔ tailscale` 내부 IPv4 `/28` 서브넷 접두사 |
| `TRANSIT_PREFIX6` | `fd48:7076:6700:1` | `console ↔ tailscale` 내부 IPv6 `/64` 서브넷 접두사 |

## 동작 방식

### 라우팅 및 DNS

- Exit Node는 VPN 모드에서 Proton DNS(`10.2.0.1`), 직결 모드에서 호스트 로컬 리졸버를 사용합니다. 클라이언트가 다른 DNS 서버(VPN 모드의 `10.2.0.1:53` UDP/TCP 포함)로 직접 질의하면 선택된 경로를 통해 전달됩니다.
- 앱 프록시와 Exit TUN 모두 사설망 목적지(`ip_is_private`)를 차단해 게이트웨이 뒤의 루프백·LAN 서비스로의 우회 접근을 막습니다.
- 자동 추천은 Secure Core와 Tor를 제외하며, 수동 연결은 검증된 듀얼스택(`IPv6`) 서버만 허용합니다. 전체 계정 카탈로그는 **전체 목록** 탭에서 조회할 수 있습니다.

### 연결 검증 · 복구 · 인증서 자동 갱신

- 트래픽을 열기 전과 정상 동작 중 60초마다 `sing-box`를 통해 IPv4 HTTPS 연결을 검증합니다(Cloudflare 우선, 실패 시 Google). VPN 개통 시 두 대상 모두 실패하면 트래픽을 차단한 채 같은 터널을 최대 8초 더 검증합니다. 이미 열린 회선은 첫 검증 실패부터 트래픽을 차단하고, 두 번째도 실패하면 엔진을 중지한 뒤 복구를 시작합니다. VPN 모드에서 IPv6는 터널 경로만 사용하며 IPv6에만 장애가 생겨도 정상 IPv4 연결은 유지됩니다.
- 자동 모드에서 현재 서버 부하가 `91%` 이상이 되면, 같은 국가에 더 낮은 점수와 `90%` 이하 부하를 가진 적격 서버가 있을 때만 전환합니다.
- 활성 Proton WireGuard 인증서는 예약 갱신 시점에 동일 키로 자동 갱신되어 기존 연결을 유지합니다. 인증서가 만료되면 재검증 전까지 터널을 중지합니다.

### 데이터 영속성 및 삭제

- Proton 세션·정책·인증서는 `account` 볼륨에, 콘솔 관리자 토큰은 `console-state` 볼륨에, Tailscale 노드 식별 정보는 `ts-state` 볼륨에 저장됩니다. 업그레이드 시 동일한 Compose 프로젝트명과 볼륨을 유지하면 이 데이터가 보존됩니다.
- 완전히 삭제하려면 콘솔 **설정**에서 Proton 로그아웃(발급 인증서 폐기) 후 [Tailscale Machines](https://login.tailscale.com/admin/machines)에서 노드를 제거하고 아래 명령을 실행합니다.

```sh
docker compose down --volumes --rmi local
```

## 개발

소스에서 두 이미지를 직접 빌드할 수 있습니다.

```sh
docker compose -f compose.yaml -f compose.build.yaml build
```

백엔드·프론트엔드 검증 명령:

```sh
# 백엔드 (Python + uv)
uv sync --locked
uv run ruff format --check
uv run ruff check
uv run ty check
uv run pytest

# 프론트엔드 (Node 24 + pnpm)
cd web
pnpm install --frozen-lockfile
pnpm format:check
pnpm lint
pnpm typecheck
pnpm test
pnpm build
```

개발 규칙, Changesets 릴리스 절차, PR 작성 기준은 [CONTRIBUTING.md](CONTRIBUTING.md)를, 보안 모델 및 취약점 제보 절차는 [SECURITY.md](SECURITY.md)를 참고하세요.

## 라이선스

Proton VPN Gateway는 [GNU General Public License v3.0 (GPL-3.0-only)](LICENSE) 라이선스를 따릅니다. 서드파티 고지 및 업스트림 라이선스는 [THIRD_PARTY.md](THIRD_PARTY.md)에서 확인할 수 있습니다.
