# Licensing and upstream components

Project source is distributed under GPL-3.0-only; see LICENSE. This project is independent of Proton, Tailscale and Gluetun.

| Component | Use and upstream source |
| --- | --- |
| [chi v5.5.0](https://github.com/go-chi/chi/tree/v5.5.0) | MIT. Linked by the web service. License in licenses/chi-LICENSE. |
| [SCS v2.9.0](https://github.com/alexedwards/scs) | MIT. Manages opaque browser sessions stored in the web process. See licenses/scs-LICENSE. |
| [Go](https://go.dev/src/LICENSE) | Go runtime and standard library. License in licenses/go-LICENSE. |
| [Proton VPN API core](https://github.com/ProtonVPN/python-proton-vpn-api-core) | Official Debian package 6.2.0, installed unmodified from Proton’s package repository. Upstream includes GPL-3.0 code. The installed packages retain their copyright files under /usr/share/doc. |
| [Gluetun](https://github.com/passteque/gluetun) and [Tailscale](https://github.com/tailscale/tailscale) | Compose pulls the upstream images. Their licenses and build materials are maintained by the respective upstream projects. |

The web image is built from the root Dockerfile. It includes the project license and notices under `/usr/share/doc/proton-vpn-gateway/` and Debian package copyright files under `/usr/share/doc/`.

When redistributing an image, inventory its exact package versions and provide the corresponding sources and notices for the components you distribute.

The frontend uses React, TanStack Query, Valibot, shadcn/ui and Radix, Tailwind CSS, Lucide and the self-hosted Inter font. Vite includes bundled dependency notices under `/notices/bundle.md` in the build output. Inter and shadcn/ui notices are also shipped in the frontend's `notices` folder.
