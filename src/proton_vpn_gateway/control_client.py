"""HTTP transport shared by the console and local operator CLI."""

from __future__ import annotations

import httpx

SOCKET_PATH = "/run/gateway/control.sock"


def control_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.AsyncHTTPTransport(uds=SOCKET_PATH),
        base_url="http://gateway",
        timeout=httpx.Timeout(5.0, read=None),
    )
