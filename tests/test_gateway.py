from __future__ import annotations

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

    endpoint = {"type": "wireguard", "tag": "proton"}
    vpn_cfg = engine_config(endpoint)
    assert vpn_cfg["endpoints"] == [endpoint]
    assert vpn_cfg["route"]["final"] == "proton"
    assert vpn_cfg["dns"]["servers"][0]["detour"] == "proton"

    direct_cfg = engine_config(None)
    assert direct_cfg["outbounds"] == [{"type": "direct", "tag": "wan"}]
    assert direct_cfg["route"]["final"] == "wan"
    assert direct_cfg["dns"]["servers"][0]["type"] == "local"
