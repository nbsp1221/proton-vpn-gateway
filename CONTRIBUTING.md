# Contributing

## Find the code

| To change | Start here |
| --- | --- |
| Gateway startup or a CLI command | [main.go](main.go) starts the process. [command.go](internal/gateway/command.go) dispatches commands. |
| Server selection, failover or egress checks | [controller.go](internal/gateway/controller.go) owns routing policy, [gluetun.go](internal/gateway/gluetun.go) applies the route, and [health.go](internal/gateway/health.go) verifies it. |
| Proton login, catalog or credentials | [client.py](internal/proton/client.py) calls the Proton SDK. [proton.go](internal/gateway/proton.go) invokes the helper and reads its results. |
| Console API or browser UI | [router.go](internal/gateway/router.go) registers HTTP routes. [web/src](web/src) contains the React app, its API client in `lib/`, and shadcn primitives in `components/ui/`. |
| Container startup or networking | Edit the [Compose source](deploy/compose.yaml) or the scripts under [deploy/](deploy). Regenerate the [distribution file](compose.yaml) using the [Compose distribution instructions](#compose-distribution). |

## Build and test

The Docker build checks frontend lint, formatting and types, bundles the UI, then runs Go tests and `go vet`. It builds without Proton or Tailscale credentials.

To run the checks outside Docker, use Linux with the Go version in [go.mod](go.mod) and Node.js 24 with npm. Build the frontend first because Go embeds Vite's `web/dist/` output.

```sh
(cd web && npm ci && npm run build)
go test ./...
go vet ./...
go build -o /tmp/gateway .
```

To build the controller locally, set `GATEWAY_IMAGE=proton-vpn-gateway:local` in `.env`, then run:

```sh
docker build -t proton-vpn-gateway:local .
docker compose pull gluetun tailscale
docker compose up -d --pull never
```

On a fresh install, use `docker compose exec web gateway access` to open the console and connect both accounts.

For interactive UI development, run `npm run dev` inside `web/` after installing dependencies. Vite forwards API calls to `http://127.0.0.1:9180` by default. Set `GATEWAY_DEV_UPSTREAM` to choose another controller. Route changes in the dev UI affect the connected gateway.

## Formatting and linting

In `web/`, run `npm run lint` for type-aware Oxlint and the remaining ESLint rules, and `npm run format:check` to check Oxfmt formatting. Use `npm run format` to apply it. The React configuration comes from [retn0-lint-configs](https://github.com/nbsp1221/retn0-lint-configs).

Git checks out project text with LF, including shell scripts embedded in the release Compose file. Windows batch scripts use CRLF. Editors with EditorConfig support pick up these endings and the language-specific indentation settings automatically. Use `gofmt` for Go.

Go tests live beside the implementation in `*_test.go` files. For a change to networking or failover, also follow the [two-client verification guide](docs/verification.md) on a disposable gateway.

## Compose distribution

Edit `deploy/compose.yaml` and the referenced shell scripts, then run `npm ci && npm run compose` from the root. Commit the generated root `compose.yaml`. It contains versioned images and embeds the read-only configs, so copying the file and cloning a release install the same stack. Changesets regenerates it when bumping the version.

## CI and container releases

To reproduce [CI](.github/workflows/ci.yml), run these commands from the repository root on a disposable Linux/amd64 Docker host with the [installation prerequisites](README.md#quick-start) and Node.js 24.

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm run compose -- --check
bash scripts/verify-image.sh
GATEWAY_IMAGE=proton-vpn-gateway:ci bash scripts/verify-install.sh
```

The first check compares the distributed Compose file with its sources. The [image check](scripts/verify-image.sh) builds the controller and smoke-tests it with external networking disabled. The [installation check](scripts/verify-install.sh) copies only the release YAML into an empty directory, starts the stack, compares the mounted configs with the sources and verifies that recreating the web service preserves the console token. It uses its own Compose project and volumes but requires available host ports and transit subnets.

For a user-facing change, run `npm ci` and `npm run changeset` at the repository root. Select the gateway, choose a patch, minor or major bump, and describe what changes for users. Include the generated Markdown file in your commit. The root package tracks the gateway release version. The console has its own dependencies under `web/`.

Changesets collects pending entries from `main` into one **Release Proton VPN Gateway** pull request. Review the version and the cumulative `CHANGELOG.md`, then merge the PR when you want to publish. The [release workflow](.github/workflows/release.yml) builds and tests the merged revision, publishes its versioned GHCR image, and creates a matching Git tag and GitHub Release with the version notes and standalone Compose file. The latest stable release also updates the `latest` image tag.

The publish job installs the versioned image using the default release Compose file and compares the uploaded file with the checkout before advancing the GHCR `latest` tag. If publication is interrupted, rerun **Publish merged release** on the original merge event. It can reuse a versioned image from that revision. If a draft already exists, inspect its origin and assets before resolving it. A missing or mismatched published Compose file requires investigation before promotion. Use the release with the [upgrade instructions](docs/operations.md#upgrades).
