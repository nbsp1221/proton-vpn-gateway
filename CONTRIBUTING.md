# Contributing to Proton VPN Gateway

Thank you for your interest in improving Proton VPN Gateway.

## Development Environment

- **Python 3.13+** with [`uv`](https://docs.astral.sh/uv/)
- **Node.js 24+** with **`pnpm`** (managed via Corepack)
- **Linux Docker host** with `/dev/net/tun`, Docker Engine 28.0+, and Docker Compose 2.36+ for end-to-end container checks

## Running Checks Locally

```sh
# Backend
uv sync --locked
uv run ruff format --check
uv run ruff check
uv run ty check
uv run pytest

# Frontend
cd web
pnpm install --frozen-lockfile
pnpm format:check
pnpm lint
pnpm typecheck
pnpm test
pnpm build
```

Shell and Compose hygiene (Linux):

```sh
(
  set -e
  for script in docker/console-start.sh docker/gateway-access tailscale/start.sh; do
    sh -n "$script"
  done
  for script in scripts/verify-install.sh scripts/publish-release.sh; do
    bash -n "$script"
  done
  docker compose -f compose.yaml -f compose.build.yaml config >/dev/null
)
```

To test a full fresh Compose installation locally on Linux:

```sh
docker compose -f compose.yaml -f compose.build.yaml build
bash scripts/verify-install.sh
```

## Pull Request Guidelines

1. **Keep changes focused** — One logical fix or feature per pull request.
2. **Add regression tests** — Bug fixes should include a failing-then-passing automated test or real install verification step.
3. **Follow commit style** — This repository uses [Gitmoji](https://gitmoji.dev/) prefixes with concise imperative English subjects (e.g. `🐛 Fix ...`, `✨ Add ...`, `📝 Update ...`).
4. **Add a Changeset when user-visible** — Run `pnpm install --frozen-lockfile && pnpm changeset` from the repository root for user-facing changes. Docs-only or internal test changes do not need a Changeset.
5. **Respect UI conventions** — Keep web UI components aligned with the existing shadcn/ui design system and ensure both English (`en`) and Korean (`ko`) translations stay in sync.
6. **Sanitize logs and examples** — Never commit credentials, tokens, private tailnet IPs, or personal hostnames.

## Reporting Bugs & Suggesting Features

- Use the [Bug Report](https://github.com/nbsp1221/proton-vpn-gateway/issues/new?template=bug_report.yml) or [Feature Request](https://github.com/nbsp1221/proton-vpn-gateway/issues/new?template=feature_request.yml) templates.
- For setup questions or homelab deployment tips, use [GitHub Discussions](https://github.com/nbsp1221/proton-vpn-gateway/discussions).
- For security vulnerabilities, follow [SECURITY.md](SECURITY.md) instead of opening a public issue.
