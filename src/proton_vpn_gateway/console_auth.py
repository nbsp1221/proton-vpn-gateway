"""Installation token login with Litestar's server-side session backend."""

from __future__ import annotations

import hashlib
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from litestar import Request, Response, post
from litestar.connection import ASGIConnection
from litestar.exceptions import HTTPException
from litestar.handlers import BaseRouteHandler, HTTPRouteHandler
from litestar.middleware.session.server_side import (
    ServerSideSessionBackend,
    ServerSideSessionConfig,
)
from litestar.params import JSONBody

TOKEN_PATH = Path.home() / ".config/gateway/admin-token"
_LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")


def installation_token() -> str:
    try:
        return TOKEN_PATH.read_text().strip()
    except FileNotFoundError:
        token = secrets.token_hex(32)
        with TOKEN_PATH.open("x") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(token + "\n")
        return token


def _is_trusted_origin(request: Request[Any, Any, Any]) -> bool:
    origin = urlsplit(request.headers.get("origin", ""))
    if origin.netloc != request.headers.get("host"):
        return False

    return origin.scheme == "https" or (
        origin.scheme == "http" and origin.hostname in _LOOPBACK_HOSTS
    )


@dataclass
class Unlock:
    token: str


class ConsoleAuth:
    def __init__(self, token: str) -> None:
        self.digest = hashlib.sha256(token.encode()).digest()
        self.cookie = "__Host-pvg-" + self.digest.hex()[:12]

        config = ServerSideSessionConfig(key=self.cookie, secure=True, samesite="strict")
        if seconds := os.environ.get("CONSOLE_SESSION_MAX_AGE_SECONDS"):
            if not seconds.isascii() or not seconds.isdecimal() or int(seconds) < 1:
                raise ValueError("CONSOLE_SESSION_MAX_AGE_SECONDS must be a positive integer")
            config.max_age = int(seconds)

        self.sessions = ServerSideSessionBackend(config)

    async def unlocked(self, request: ASGIConnection[Any, Any, Any, Any]) -> bool:
        session_id = request.cookies.get(self.cookie)
        return bool(
            session_id and await self.sessions.get(session_id, request.app.stores.get("sessions"))
        )

    async def require_admin(
        self,
        connection: ASGIConnection[Any, Any, Any, Any],
        _: BaseRouteHandler,
    ) -> None:
        if not await self.unlocked(connection):
            raise HTTPException(status_code=401, detail="Unlock the console first.")

    def routes(self) -> list[HTTPRouteHandler]:
        @post("/api/session/login", status_code=200)
        async def unlock(
            request: Request[Any, Any, Any], data: JSONBody[Unlock]
        ) -> Response[dict[str, bool]]:
            if not _is_trusted_origin(request):
                raise HTTPException(status_code=403, detail="Use HTTPS or a loopback connection.")

            submitted = hashlib.sha256(data.token.strip().encode()).digest()
            if not secrets.compare_digest(self.digest, submitted):
                raise HTTPException(status_code=401, detail="Invalid console token.")

            session_id = self.sessions.generate_session_id()
            await self.sessions.set(session_id, b"admin", request.app.stores.get("sessions"))

            response = Response({"unlocked": True})
            response.set_cookie(
                self.cookie,
                session_id,
                secure=True,
                httponly=True,
                samesite="strict",
            )
            return response

        @post("/api/session/logout", status_code=200)
        async def lock_console(request: Request[Any, Any, Any]) -> Response[dict[str, bool]]:
            session_id = request.cookies.get(self.cookie)
            if session_id:
                await self.sessions.delete(session_id, request.app.stores.get("sessions"))

            response = Response({"unlocked": False})
            response.set_cookie(
                self.cookie,
                "",
                max_age=0,
                secure=True,
                httponly=True,
                samesite="strict",
            )
            return response

        return [unlock, lock_console]
