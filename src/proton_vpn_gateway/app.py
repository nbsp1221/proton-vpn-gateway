"""Browser-facing console for Proton VPN Gateway."""

from __future__ import annotations

import hashlib
import os
import secrets
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from litestar import Litestar, Request, Response, get, route
from litestar.config.csrf import CSRFConfig
from litestar.exceptions import HTTPException
from litestar.static_files import create_static_files_router

from proton_vpn_gateway.console_auth import TOKEN_PATH, ConsoleAuth, installation_token
from proton_vpn_gateway.control_client import control_client


def _load_or_create_csrf_secret(path: Path) -> str:
    if not path.exists():
        temporary = path.with_suffix(".tmp")
        temporary.write_text(secrets.token_hex(32))
        temporary.replace(path)

    return path.read_text()


def _allowed_hosts(console_url: str) -> list[str]:
    parsed = urlsplit(console_url)
    port = parsed.port or (443 if parsed.scheme == "https" else 9180)
    candidates = [
        parsed.netloc,
        f"127.0.0.1:{port}",
        f"localhost:{port}",
        f"[::1]:{port}",
        "127.0.0.1:8080",
    ]
    if port in (80, 443):
        if parsed.hostname:
            candidates.append(parsed.hostname)
        candidates.extend(("127.0.0.1", "localhost", "[::1]"))
    return list(dict.fromkeys(host for host in candidates if host))


def create_app() -> Litestar:
    TOKEN_PATH.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    console = ConsoleAuth(installation_token())
    csrf_secret = _load_or_create_csrf_secret(TOKEN_PATH.with_name("csrf.key"))
    # Browser cookies are scoped to a host, including its other console ports.
    csrf_cookie = "gateway_csrf_" + hashlib.sha256(csrf_secret.encode()).hexdigest()[:16]
    client = control_client()

    async def forward(request: Request[Any, Any, Any]) -> httpx.Response:
        path = request.url.path
        if any(part in (".", "..") for part in path.split("/")):
            raise HTTPException(status_code=404)
        try:
            return await client.request(
                request.method,
                httpx.URL(path=path, query=request.scope["query_string"] or None),
                content=await request.body(),
                headers={"Content-Type": request.headers["Content-Type"]}
                if "Content-Type" in request.headers
                else None,
            )
        except httpx.RequestError as exc:
            raise HTTPException(status_code=503, detail="The VPN gateway is unavailable.") from exc

    def relay(reply: httpx.Response) -> Response[bytes]:
        return Response(
            reply.content,
            status_code=reply.status_code,
            media_type=reply.headers.get("Content-Type"),
        )

    @get("/api/csrf")
    async def csrf() -> dict[str, str]:
        return {"csrf_cookie": csrf_cookie}

    @get("/api/session")
    async def status(request: Request[Any, Any, Any]) -> dict[str, Any] | Response[bytes]:
        if not await console.unlocked(request):
            return {"phase": "locked", "csrf_cookie": csrf_cookie}

        reply = await forward(request)
        if not reply.is_success:
            return relay(reply)
        return {**reply.json(), "csrf_cookie": csrf_cookie}

    @route("/api/{command:path}", http_method=["GET", "POST"], guards=[console.require_admin])
    async def gateway_request(request: Request[Any, Any, Any]) -> Response[bytes]:
        return relay(await forward(request))

    return Litestar(
        route_handlers=[
            csrf,
            status,
            *console.routes(),
            gateway_request,
            create_static_files_router(path="/", directories=["public"], html_mode=True),
        ],
        csrf_config=CSRFConfig(secret=csrf_secret, cookie_name=csrf_cookie),
        on_shutdown=[client.aclose],
        allowed_hosts=_allowed_hosts(os.environ["CONSOLE_URL"]),
        openapi_config=None,
    )
