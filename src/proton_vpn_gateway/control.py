"""Local control API for the headless VPN gateway."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace

from litestar import Litestar, get, post
from litestar.exceptions import HTTPException
from litestar.params import JSONBody
from proton.vpn.core.session_holder import ClientTypeMetadata, SessionHolder

from proton_vpn_gateway import tailnet
from proton_vpn_gateway.gateway import Gateway, routable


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


holder = SessionHolder(ClientTypeMetadata(type="cli"))
lock = asyncio.Lock()
gateway = Gateway(holder, lock)


def phase() -> str:
    if holder.session.needs_twofa:
        return "twofa"
    if holder.session.logged_in:
        return "authenticated"
    return "login"


@get("/health")
async def health() -> dict[str, bool]:
    return {"ready": True}


@get("/api/session")
async def status() -> dict[str, str]:
    async with lock:
        return {"phase": phase()}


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
        health,
        status,
        *gateway.routes(),
        tailnet.status,
        tailnet.advertise,
        login,
        second_factor,
        servers,
        logout,
    ],
    on_startup=[gateway.startup],
    on_shutdown=[gateway.shutdown],
    openapi_config=None,
)
