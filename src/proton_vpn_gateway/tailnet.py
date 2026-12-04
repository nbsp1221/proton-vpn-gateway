"""Use the operator interface of the official tailscale CLI over its Unix socket."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlsplit

from litestar import get, post
from litestar.exceptions import HTTPException
from litestar.params import JSONBody

MANAGEMENT_TIMEOUT = 10
TAILSCALE_SOCKET = "/var/run/tailscale/tailscaled.sock"


@asynccontextmanager
async def management_request() -> AsyncGenerator[None]:
    try:
        async with asyncio.timeout(MANAGEMENT_TIMEOUT):
            yield
    except TimeoutError:
        raise HTTPException(
            status_code=503,
            detail="Tailscale timed out. Check the node status before retrying.",
        ) from None


async def cli(*args: str) -> bytes:
    proc = await asyncio.create_subprocess_exec(
        "tailscale",
        f"--socket={TAILSCALE_SOCKET}",
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )

    try:
        output, _ = await proc.communicate()
    except asyncio.CancelledError:
        if proc.returncode is None:
            proc.kill()
        await proc.wait()
        raise

    if proc.returncode:
        raise HTTPException(
            status_code=503,
            detail="Tailscale is not ready. Check the node and retry.",
        )

    return output


@get("/api/tailnet")
async def status() -> dict[str, Any]:
    async with management_request():
        info: dict[str, Any] = json.loads(await cli("status", "--json", "--peers=false"))
        prefs: dict[str, Any] = json.loads(await cli("debug", "prefs"))

    link = info.get("AuthURL", "")
    url = urlsplit(link)
    routes = prefs.get("AdvertiseRoutes") or []

    return {
        "state": info["BackendState"],
        "addresses": info.get("TailscaleIPs") or [],
        "available": bool((info.get("Self") or {}).get("ExitNodeOption")),
        "login_url": link if url.scheme == "https" and url.netloc == "login.tailscale.com" else "",
        "advertising": "0.0.0.0/0" in routes and "::/0" in routes,
    }


@post("/api/tailnet/advertise", status_code=200)
async def advertise(data: JSONBody[dict[str, bool]]) -> dict[str, bool]:
    if type(data.get("enabled")) is not bool:
        raise HTTPException(status_code=400, detail="Choose whether to advertise the exit node.")

    async with management_request():
        await cli("set", "--advertise-exit-node=" + str(data["enabled"]).lower())

    return {"saved": True}
