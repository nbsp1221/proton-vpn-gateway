from __future__ import annotations

from pathlib import Path

import pytest
from litestar import Litestar, Router, get
from litestar.testing import AsyncTestClient

from proton_vpn_gateway.console_auth import ConsoleAuth


def _build_auth_app(token: str = "test-secret-token") -> tuple[Litestar, ConsoleAuth]:
    auth = ConsoleAuth(token)

    @get("/api/protected")
    async def protected() -> dict[str, bool]:
        return {"ok": True}

    app = Litestar(
        route_handlers=[
            Router(path="/", guards=[auth.require_admin], route_handlers=[protected]),
            *auth.routes(),
        ],
    )
    return app, auth


async def test_console_auth_unlock_and_lock_flow() -> None:
    app, auth = _build_auth_app("super-secret-token")

    async with AsyncTestClient(app=app, base_url="http://127.0.0.1:9180") as client:
        denied = await client.get("/api/protected")
        assert denied.status_code == 401

        bad_origin = await client.post(
            "/api/session/login",
            json={"token": "super-secret-token"},
            headers={"origin": "http://evil.example", "host": "127.0.0.1:9180"},
        )
        assert bad_origin.status_code == 403

        wrong_token = await client.post(
            "/api/session/login",
            json={"token": "wrong"},
            headers={"origin": "http://127.0.0.1:9180", "host": "127.0.0.1:9180"},
        )
        assert wrong_token.status_code == 401

        login = await client.post(
            "/api/session/login",
            json={"token": "super-secret-token"},
            headers={"origin": "http://127.0.0.1:9180", "host": "127.0.0.1:9180"},
        )
        assert login.status_code == 200
        assert login.json() == {"unlocked": True}
        session_cookie = login.cookies.get(auth.cookie)
        assert session_cookie
        client.cookies.set(auth.cookie, session_cookie)

        allowed = await client.get("/api/protected")
        assert allowed.status_code == 200
        assert allowed.json() == {"ok": True}

        locked = await client.post("/api/session/logout")
        assert locked.status_code == 200
        assert locked.json() == {"unlocked": False}

        client.cookies.set(auth.cookie, session_cookie)
        after_logout = await client.get("/api/protected")
        assert after_logout.status_code == 401


def test_allowed_hosts_follows_console_url_port(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("CONSOLE_URL", "http://127.0.0.1:9181")
    monkeypatch.setattr("proton_vpn_gateway.gateway.ROOT", tmp_path)
    monkeypatch.setattr("proton_vpn_gateway.console_auth.TOKEN_PATH", tmp_path / "admin-token")

    from proton_vpn_gateway.app import _allowed_hosts

    hosts = _allowed_hosts("http://127.0.0.1:9181")
    assert "127.0.0.1:9181" in hosts
    assert "localhost:9181" in hosts
    assert "127.0.0.1:8080" in hosts

    https_hosts = _allowed_hosts("https://vpn.example.com")
    assert "vpn.example.com" in https_hosts
    assert "127.0.0.1:8080" in https_hosts

    http_default_hosts = _allowed_hosts("http://127.0.0.1:80")
    assert "127.0.0.1" in http_default_hosts
    assert "localhost" in http_default_hosts


def test_installation_token_creates_atomically_and_rejects_empty_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from proton_vpn_gateway import console_auth

    token_path = tmp_path / "admin-token"
    monkeypatch.setattr(console_auth, "TOKEN_PATH", token_path)

    generated = console_auth.installation_token()
    assert len(generated) == 64
    assert console_auth.installation_token() == generated
    assert not token_path.with_suffix(".tmp").exists()

    token_path.write_text("")
    with pytest.raises(ValueError, match="empty or malformed"):
        console_auth.installation_token()

    with pytest.raises(ValueError, match="must not be empty"):
        ConsoleAuth("   ")
