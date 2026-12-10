from __future__ import annotations

from pathlib import Path

import httpx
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


def test_allowed_hosts_follows_console_url_port() -> None:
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


async def test_console_proxies_gateway_routes_only_after_unlock(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from proton_vpn_gateway import app as console

    token_path = tmp_path / "admin-token"
    token = "test-console-token-" * 3
    token_path.write_text(token)
    monkeypatch.setattr(console, "TOKEN_PATH", token_path)
    monkeypatch.setattr("proton_vpn_gateway.console_auth.TOKEN_PATH", token_path)
    monkeypatch.setenv("CONSOLE_URL", "https://gateway.example")
    monkeypatch.chdir(tmp_path)
    (tmp_path / "public").mkdir()
    requests: list[httpx.Request] = []
    offline = False
    provider_error = False

    def gateway(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert "cookie" not in request.headers
        if offline:
            raise httpx.ConnectError("Gateway unavailable", request=request)
        if request.url.path == "/api/session":
            if provider_error:
                return httpx.Response(500, json={"detail": "Provider session could not be read."})
            return httpx.Response(200, json={"phase": "authenticated"})
        if request.url.path == "/api/tailnet/advertise":
            return httpx.Response(200, json={"saved": True})
        return httpx.Response(409, json={"detail": "test upstream detail"})

    upstream = httpx.AsyncClient(transport=httpx.MockTransport(gateway), base_url="http://gateway")
    monkeypatch.setattr(console, "control_client", lambda: upstream)
    async with AsyncTestClient(
        app=console.create_app(), base_url="https://gateway.example"
    ) as client:
        locked = await client.get("/api/session")
        assert locked.json()["phase"] == "locked"
        assert (await client.get("/api/gateway")).status_code == 401
        assert not requests

        csrf_name = locked.json()["csrf_cookie"]
        headers = {"origin": "https://gateway.example", "x-csrftoken": client.cookies[csrf_name]}
        response = await client.post("/api/session/login", json={"token": token}, headers=headers)
        assert response.json() == {"unlocked": True}
        assert (await client.get("/api/session")).json()["phase"] == "authenticated"
        assert (await client.post("/api/gateway", json={})).status_code == 403
        result = await client.post("/api/gateway", json={"mode": "off"}, headers=headers)
        assert result.status_code == 409
        assert result.json() == {"detail": "test upstream detail"}
        assert [request.url.path for request in requests] == ["/api/session", "/api/gateway"]
        assert requests[-1].content == b'{"mode":"off"}'

        advertised = await client.post(
            "/api/tailnet/advertise", json={"enabled": True}, headers=headers
        )
        assert advertised.status_code == 200 and advertised.json() == {"saved": True}
        assert requests[-1].url.path == "/api/tailnet/advertise"
        count = len(requests)
        assert (await client.patch("/api/gateway", json={}, headers=headers)).status_code == 405
        assert (await client.get("/api/%2e%2e/health")).status_code == 404
        assert len(requests) == count

        provider_error = True
        failed = await client.get("/api/session")
        assert failed.status_code == 500
        assert failed.json() == {"detail": "Provider session could not be read."}
        offline = True
        assert (await client.get("/api/session")).status_code == 503
        assert (await client.get("/api/csrf")).json() == {"csrf_cookie": csrf_name}
        locked_again = await client.post("/api/session/logout", json={}, headers=headers)
        assert locked_again.json() == {"unlocked": False}
        assert (await client.get("/api/session")).json()["phase"] == "locked"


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
