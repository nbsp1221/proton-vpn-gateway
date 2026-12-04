from __future__ import annotations

import json

import pytest
from litestar import Litestar
from litestar.testing import AsyncTestClient

from proton_vpn_gateway import tailnet


async def test_tailnet_status_filters_untrusted_login_url(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_cli(*args: str) -> bytes:
        if args[0] == "status":
            return json.dumps(
                {
                    "BackendState": "NeedsLogin",
                    "AuthURL": "https://evil.example/a/123",
                    "TailscaleIPs": ["100.64.0.1"],
                    "Self": {"ExitNodeOption": False},
                }
            ).encode()
        return json.dumps({"AdvertiseRoutes": ["0.0.0.0/0", "::/0"]}).encode()

    monkeypatch.setattr(tailnet, "cli", fake_cli)
    app = Litestar(route_handlers=[tailnet.status, tailnet.advertise])

    async with AsyncTestClient(app=app) as client:
        response = await client.get("/api/tailnet")
        assert response.status_code == 200
        data = response.json()
        assert data["login_url"] == ""
        assert data["advertising"] is True


async def test_tailnet_status_accepts_official_login_url(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_cli(*args: str) -> bytes:
        if args[0] == "status":
            return json.dumps(
                {
                    "BackendState": "NeedsLogin",
                    "AuthURL": "https://login.tailscale.com/a/abc123",
                    "TailscaleIPs": [],
                    "Self": {"ExitNodeOption": True},
                }
            ).encode()
        return json.dumps({"AdvertiseRoutes": []}).encode()

    monkeypatch.setattr(tailnet, "cli", fake_cli)
    app = Litestar(route_handlers=[tailnet.status, tailnet.advertise])

    async with AsyncTestClient(app=app) as client:
        response = await client.get("/api/tailnet")
        assert response.status_code == 200
        data = response.json()
        assert data["login_url"] == "https://login.tailscale.com/a/abc123"
        assert data["available"] is True
        assert data["advertising"] is False
