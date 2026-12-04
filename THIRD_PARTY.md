# Project and third-party notices

Proton VPN Gateway is licensed under [GPL-3.0-only](LICENSE). It is an independent project. The console image includes this file, the project license and upstream notices under `/usr/share/doc/proton-vpn-gateway/`.

| Distributed component | Source and notices |
| --- | --- |
| Proton VPN API core | The console installs the unmodified [Proton Debian package](https://github.com/ProtonVPN/python-proton-vpn-api-core/tree/v6.2.0). Package copyright files are in `/usr/share/doc/` in the image. |
| sing-box | The console uses the upstream [Linux release](https://github.com/SagerNet/sing-box/releases/tag/v1.14.7). See the [source](https://github.com/SagerNet/sing-box/tree/v1.14.7) and [license](licenses/sing-box-LICENSE). |
| Tailscale | The console includes the CLI from the official image. The gateway's Tailscale image extends the same upstream image with a routing script. See the [source](https://github.com/tailscale/tailscale/tree/v1.104.7) and [license](licenses/tailscale-LICENSE). |
| Go | The Go binaries include the runtime and standard library. See the [Go license](licenses/go-LICENSE). |
| Web console | Vite generates dependency notices at `/notices/bundle.md`. The web build also ships the [shadcn/ui license](web/public/notices/shadcn.txt) and the [Figtree font license](web/public/notices/figtree.txt). |

The Dockerfiles record the base images and build steps. The Python and web lockfiles record the resolved application dependencies. The source for each project release is available from its matching [Git tag](https://github.com/nbsp1221/proton-vpn-gateway/tags).
