# Contributing

## Find the code

| To change | Start here |
| --- | --- |
| Gateway startup or a CLI command | [main.go](main.go) starts the process. [command.go](internal/gateway/command.go) dispatches commands. |
| Server selection, failover or egress checks | [controller.go](internal/gateway/controller.go) owns routing policy, [gluetun.go](internal/gateway/gluetun.go) applies the route, and [health.go](internal/gateway/health.go) verifies it. |
| Proton login, catalog or credentials | [client.py](internal/proton/client.py) calls the Proton SDK. [proton.go](internal/gateway/proton.go) invokes the helper and reads its results. |
| Console API or browser UI | [router.go](internal/gateway/router.go) registers HTTP routes. [web/src](web/src) contains the React app, its API client in `lib/`, and shadcn primitives in `components/ui/`. |
| Container startup or networking | [compose.yaml](compose.yaml) defines the stack and mounts the [Gluetun and Tailscale configuration](deploy). |

## Build and test

From the repository root, run `docker compose build web`. This lints, checks formatting, typechecks and bundles the UI, then runs the Go tests and `go vet` on Linux and builds the image. Building requires no Proton or Tailscale credentials.

To run the checks outside Docker, use Linux with the Go version in [go.mod](go.mod) and Node.js 24 with npm. Build the frontend first because Go embeds Vite's `web/dist/` output.

```sh
(cd web && npm ci && npm run build)
go test ./...
go vet ./...
go build -o /tmp/gateway .
```

To build the controller locally, set `GATEWAY_IMAGE=proton-vpn-gateway:local` in `.env`, then run:

```sh
docker compose build web
docker compose pull gluetun tailscale
docker compose up -d --pull never web
```

On a fresh install, finish Proton setup before running `docker compose up -d --pull never` to start the network services.

For interactive UI development, run `npm run dev` inside `web/` after installing dependencies. Vite forwards API calls to `http://127.0.0.1:9180` by default. Set `GATEWAY_DEV_UPSTREAM` to choose another controller. Route changes in the dev UI affect the connected gateway.

## Formatting and linting

In `web/`, run `npm run lint` for type-aware Oxlint and the remaining ESLint rules, and `npm run format:check` to check Oxfmt formatting. Use `npm run format` to apply it. The React configuration comes from [retn0-lint-configs](https://github.com/nbsp1221/retn0-lint-configs).

Git checks out project text with LF, including shell scripts mounted directly into the Linux containers. Windows batch scripts use CRLF. Editors with EditorConfig support pick up these endings and the language-specific indentation settings automatically. Use `gofmt` for Go.

Go tests live beside the implementation in `*_test.go` files. For a change to networking or failover, also follow the [two-client verification guide](docs/verification.md) on a disposable gateway.

## CI and container releases

Pull requests, pushes to `main` and manual CI runs execute [the image check](scripts/verify-image.sh) on a GitHub-hosted Linux x86-64 runner. The check validates Compose, builds the web image, and starts it with temporary state and no external network. It exercises the UI bundle, protected API, console login and the Proton helper before removing the test container. Run `bash scripts/verify-image.sh` from the repository root to reproduce it with Docker.

To publish the web image, publish a GitHub Release for a tag such as `v1.2.3` or `v1.2.3-rc.1`. The [release workflow](.github/workflows/release.yml) tests the tagged source and pushes that exact image to GHCR under the version without the leading `v`. Stable releases marked **Latest** on GitHub also update the `latest` image tag. Prereleases and backfilled versions keep their own version tags. A tag push by itself does not publish an image.

The release job uses the repository's built-in `GITHUB_TOKEN` with `packages: write`. Verify that the published image can be pulled anonymously. For an existing installation, follow the [upgrade instructions](docs/operations.md#upgrades).
