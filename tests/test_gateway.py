from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from proton.vpn.session.servers.types import ServerFeatureEnum as Feature

from proton_vpn_gateway.gateway import InvalidPolicy, Policy, engine_config, routable


def test_policy_validate_accepts_valid_modes() -> None:
    Policy(mode="blocked").validate()
    Policy(mode="off", block_off=False, proxy=False).validate()
    Policy(mode="vpn", country="JP").validate()
    Policy(mode="vpn", country="NL", server="NL#5").validate()
    Policy(mode="vpn", country="", server="").validate()


@pytest.mark.parametrize(
    "policy",
    [
        Policy(mode="unknown"),
        Policy(mode="vpn", country="JPN"),
        Policy(mode="vpn", country="12"),
        Policy(mode="vpn", country="", server="JP#1"),
    ],
)
def test_policy_validate_rejects_invalid_inputs(policy: Policy) -> None:
    with pytest.raises(InvalidPolicy):
        policy.validate()


def test_routable_requires_ipv6_and_excludes_special_features() -> None:
    eligible = SimpleNamespace(features=[Feature.IPV6], tier=2)
    no_ipv6 = SimpleNamespace(features=[], tier=2)
    secure_core = SimpleNamespace(features=[Feature.IPV6, Feature.SECURE_CORE], tier=2)
    tor = SimpleNamespace(features=[Feature.IPV6, Feature.TOR], tier=2)
    free_server = SimpleNamespace(features=[Feature.IPV6], tier=0)

    assert routable(eligible) is True
    assert routable(no_ipv6) is False
    assert routable(secure_core) is False
    assert routable(tor) is False
    assert routable(free_server) is True


def test_engine_config_for_vpn_and_direct(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRANSIT_GATEWAY", "172.30.248.2")
    monkeypatch.setenv("TRANSIT_INTERFACE", "eth1")

    endpoint = {"type": "wireguard", "tag": "proton"}
    vpn_cfg = engine_config(endpoint)
    assert vpn_cfg["endpoints"] == [endpoint]
    assert vpn_cfg["route"]["final"] == "proton"
    assert vpn_cfg["dns"]["servers"][0]["detour"] == "proton"
    proton_dns_rule = {
        "inbound": "exit",
        "ip_cidr": ["10.2.0.1/32"],
        "port": [53],
        "action": "route",
        "outbound": "proton",
    }
    private_reject_rule = {"inbound": ["app", "exit"], "ip_is_private": True, "action": "reject"}
    vpn_rules = vpn_cfg["route"]["rules"]
    assert proton_dns_rule in vpn_rules
    assert private_reject_rule in vpn_rules
    assert vpn_rules.index(proton_dns_rule) < vpn_rules.index(private_reject_rule)

    direct_cfg = engine_config(None)
    assert direct_cfg["outbounds"] == [{"type": "direct", "tag": "wan"}]
    assert direct_cfg["route"]["final"] == "wan"
    assert direct_cfg["dns"]["servers"][0]["type"] == "local"
    assert private_reject_rule in direct_cfg["route"]["rules"]
    assert all(rule.get("ip_cidr") != ["10.2.0.1/32"] for rule in direct_cfg["route"]["rules"])

    for config in (vpn_cfg, direct_cfg):
        tun = next(inbound for inbound in config["inbounds"] if inbound["type"] == "tun")
        assert tun["auto_route"] is True
        assert tun["auto_redirect"] is True
        assert tun["include_interface"] == ["eth1"]
        assert tun["dns_mode"] == "disabled"
        assert config["route"]["auto_detect_interface"] is True


async def test_guard_uses_configured_transit_interface(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import AsyncMock

    from proton_vpn_gateway import gateway as g

    run_mock = AsyncMock(return_value="")
    monkeypatch.setattr(g, "run", run_mock)
    monkeypatch.setenv("TRANSIT_INTERFACE", "eth1")

    await g.guard(ready=True, proxy=False)

    assert run_mock.await_args is not None
    stdin = run_mock.await_args.kwargs["stdin"]
    assert 'iifname "eth1" oifname "sbtun" accept' in stdin
    assert 'iifname "sbtun" oifname "eth1" accept' in stdin


async def test_proxy_toggle_cannot_open_unverified_route(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio
    from unittest.mock import AsyncMock, Mock

    from proton_vpn_gateway import gateway as g

    monkeypatch.setattr(g, "POLICY", tmp_path / "policy.json")
    guard = AsyncMock()
    monkeypatch.setattr(g, "guard", guard)
    gw = g.Gateway(None, asyncio.Lock())
    gw.policy = g.Policy(mode="vpn")
    gw.process = Mock(returncode=None)

    status = await gw._apply_non_route_change(g.Policy(mode="vpn", proxy=True))

    guard.assert_awaited_once_with(False, True)
    assert status["phase"] == "blocked"


def test_blocked_firewall_filters_transit_before_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    from proton_vpn_gateway.firewall import ruleset

    monkeypatch.setenv("TRANSIT_INTERFACE", "eth1")
    blocked = ruleset(ready=False, proxy=True)
    assert 'hook prerouting priority raw; policy accept;\n        iifname "eth1" drop' in blocked
    assert 'iifname != "lo" tcp dport 8888 drop' in blocked
    assert 'oifname != "lo" tcp sport 8888 drop' in blocked
    assert 'oifname "eth1" drop' in blocked
    open_route = ruleset(ready=True, proxy=True)
    assert 'iifname "eth1" drop' not in open_route
    assert 'oifname "eth1" drop' not in open_route
    assert "tcp sport 8888 drop" not in open_route


async def test_toggling_block_off_while_vpn_active_preserves_tunnel(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio
    from unittest.mock import AsyncMock, Mock

    from litestar import Litestar
    from litestar.testing import AsyncTestClient

    from proton_vpn_gateway import gateway as g

    monkeypatch.setattr(g, "ROOT", tmp_path)
    monkeypatch.setattr(g, "POLICY", tmp_path / "policy.json")

    gw = g.Gateway(
        SimpleNamespace(session=SimpleNamespace(logged_in=True, needs_twofa=False)), asyncio.Lock()
    )
    gw.policy = g.Policy(mode="vpn", country="JP", proxy=False, block_off=False)
    gw.process = Mock(returncode=None)
    gw.phase = "vpn"
    apply_mock = AsyncMock()
    monkeypatch.setattr(gw, "apply", apply_mock)

    app = Litestar(route_handlers=gw.routes())
    async with AsyncTestClient(app=app) as client:
        response = await client.post(
            "/api/gateway",
            json={"mode": "vpn", "country": "JP", "server": "", "proxy": False, "block_off": True},
        )

    assert response.status_code == 200
    assert gw.policy.block_off is True
    apply_mock.assert_not_awaited()


async def test_cli_selection_preserves_other_policy_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio
    from unittest.mock import AsyncMock

    from litestar import Litestar
    from litestar.testing import AsyncTestClient

    from proton_vpn_gateway import gateway as g

    gw = g.Gateway(
        SimpleNamespace(session=SimpleNamespace(logged_in=True, needs_twofa=False)), asyncio.Lock()
    )
    gw.policy = g.Policy(mode="vpn", country="JP", server="JP#160", proxy=True, block_off=True)
    validate = AsyncMock()
    apply = AsyncMock()
    monkeypatch.setattr(gw, "validate_selection", validate)
    monkeypatch.setattr(gw, "apply", apply)
    async with AsyncTestClient(app=Litestar(route_handlers=gw.routes())) as client:
        for country in ("", " ", "ß"):
            rejected = await client.patch("/api/gateway", json={"country": country})
            assert rejected.status_code == 400
        validate.assert_not_awaited()
        apply.assert_not_awaited()
        response = await client.patch("/api/gateway", json={"country": "nl"})

    assert response.status_code == 200
    policy = g.Policy(mode="vpn", country="NL", proxy=True, block_off=True)
    validate.assert_awaited_once_with(policy)
    apply.assert_awaited_once_with(policy, save=True)


async def test_late_engine_failure_does_not_open_or_verify_route(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio
    import json
    from unittest.mock import AsyncMock, Mock

    from litestar import Litestar
    from litestar.testing import AsyncTestClient

    from proton_vpn_gateway import gateway as g

    config = tmp_path / "engine.json"
    process = Mock(returncode=None)

    async def run(*args: str, **kwargs: object) -> str:
        if args[1] == "check":
            return ""
        assert args[1:3] == ("api", "version")
        listener = json.loads(config.read_text())["services"][0]
        assert listener["listen"] == "127.0.0.1"
        secret = listener["secret"]
        assert len(secret) >= 32 and secret not in args
        assert isinstance(kwargs["env"], dict) and kwargs["env"]["BOX_API_SECRET"] == secret
        process.returncode = 1
        raise RuntimeError("API unavailable")

    monkeypatch.setenv("TRANSIT_GATEWAY", "192.0.2.2")
    monkeypatch.setenv("TRANSIT_INTERFACE", "eth1")
    monkeypatch.setattr(g, "ROOT", tmp_path)
    monkeypatch.setattr(g, "CONFIG", config)
    monkeypatch.setattr(g, "POLICY", tmp_path / "policy.json")
    monkeypatch.setattr(g, "run", run)
    monkeypatch.setattr(g.asyncio, "create_subprocess_exec", AsyncMock(return_value=process))
    verify = AsyncMock()
    guard = AsyncMock()
    monkeypatch.setattr(g, "verify_ipv4", verify)
    monkeypatch.setattr(g, "guard", guard)

    gw = g.Gateway(None, asyncio.Lock())
    async with AsyncTestClient(app=Litestar(route_handlers=gw.routes())) as client:
        response = await client.post("/api/gateway", json={"mode": "off", "proxy": True})
    assert response.status_code == 503
    assert response.json()["detail"] == "Could not start the route. Client traffic is blocked."
    assert gw.status()["phase"] == "blocked"
    assert all(call.args[0] is False for call in guard.await_args_list)
    verify.assert_not_awaited()
