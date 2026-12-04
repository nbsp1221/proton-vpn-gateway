"""Litestar web console application for Proton VPN Gateway."""

from __future__ import annotations

import asyncio
import hashlib
import os
import secrets
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from litestar import Litestar, Request, Router, get, post
from litestar.config.csrf import CSRFConfig
from litestar.exceptions import HTTPException
from litestar.params import JSONBody
from litestar.static_files import create_static_files_router
from proton.vpn.core.session_holder import ClientTypeMetadata, SessionHolder

from proton_vpn_gateway import tailnet
from proton_vpn_gateway.console_auth import ConsoleAuth, installation_token
from proton_vpn_gateway.gateway import ROOT, Gateway, routable


@dataclass
class Login:
    username: str
    password: str


@dataclass
class SecondFactor:
    code: str


@dataclass
class Server:
    name: str
    country: str
    features: list[str]
    load: int | None
    routable: bool


def _load_or_create_csrf_secret(path: Path) -> str:
    if not path.exists():
        temporary = path.with_suffix(".tmp")
        temporary.write_text(secrets.token_hex(32))
        temporary.replace(path)

    return path.read_text()


holder = SessionHolder(ClientTypeMetadata(type="cli"))
lock = asyncio.Lock()
gateway = Gateway(holder, lock)

# Browser cookies are scoped to a host, including its other console ports.
ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
console = ConsoleAuth(installation_token())
csrf_secret = _load_or_create_csrf_secret(ROOT / "csrf.key")
csrf_cookie = "gateway_csrf_" + hashlib.sha256(csrf_secret.encode()).hexdigest()[:16]


def _allowed_hosts(console_url: str) -> list[str]:
    parsed = urlsplit(console_url)
    port = parsed.port or (443 if parsed.scheme == "https" else 9180)
    candidates: list[str] = [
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


def phase() -> str:
    if holder.session.needs_twofa:
        return "twofa"
    if holder.session.logged_in:
        return "authenticated"
    return "login"


@get("/api/session")
async def status(request: Request[Any, Any, Any]) -> dict[str, str]:
    if not await console.unlocked(request):
        return {"phase": "locked", "csrf_cookie": csrf_cookie}

    async with lock:
        return {"phase": phase(), "csrf_cookie": csrf_cookie}


@post("/api/login", status_code=200)
async def login(data: JSONBody[Login]) -> dict[str, str]:
    async with lock:
        if phase() != "login":
            raise HTTPException(status_code=409, detail="Refresh the current session.")

        username = data.username.strip()
        session = holder.get_session_for(username)
        result = await session.login(username, data.password)
        if not result.authenticated:
            raise HTTPException(status_code=401, detail="Proton declined sign-in.")

        return {"phase": phase()}


@post("/api/2fa", status_code=200)
async def second_factor(data: JSONBody[SecondFactor]) -> dict[str, str]:
    async with lock:
        if phase() != "twofa":
            raise HTTPException(status_code=409, detail="No pending verification.")

        result = await holder.session.provide_2fa_code(data.code.strip())
        if not result.success:
            raise HTTPException(status_code=401, detail="Proton declined the code.")

        return {"phase": phase()}


@get("/api/servers")
async def servers() -> list[Server]:
    async with lock:
        if phase() != "authenticated":
            raise HTTPException(status_code=401, detail="Sign in to Proton first.")

        session = holder.session
        if not session.vpn_account:
            await session.fetch_session_data()

        catalog = session.server_list
        if catalog is None or catalog.expired:
            catalog = await session.fetch_server_list()
        if catalog.loads_expired:
            catalog = await session.update_server_loads()

        return [
            Server(
                server.name,
                server.exit_country,
                [flag.name for flag in server.features],
                server.load,
                routable(server),
            )
            for server in catalog.get_available_servers(catalog, catalog.user_tier)
        ]


@post("/api/logout", status_code=200)
async def logout() -> dict[str, str]:
    async with lock:
        if phase() == "authenticated":
            if gateway.policy.mode == "vpn":
                await gateway.apply(replace(gateway.policy, mode="blocked"), save=True)
            await gateway.retire()

        if phase() != "login" and not await holder.session.logout():
            raise HTTPException(status_code=502, detail="Proton sign-out failed.")

        return {"phase": phase()}


app = Litestar(
    route_handlers=[
        Router(
            path="/",
            guards=[console.require_admin],
            route_handlers=[
                *gateway.routes(),
                tailnet.status,
                tailnet.advertise,
                login,
                second_factor,
                servers,
                logout,
            ],
        ),
        status,
        *console.routes(),
        create_static_files_router(path="/", directories=["public"], html_mode=True),
    ],
    csrf_config=CSRFConfig(secret=csrf_secret, cookie_name=csrf_cookie),
    on_startup=[gateway.startup],
    on_shutdown=[gateway.shutdown],
    allowed_hosts=_allowed_hosts(os.environ["CONSOLE_URL"]),
    openapi_config=None,
)
